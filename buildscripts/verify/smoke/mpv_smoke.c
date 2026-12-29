// Host libmpv smoke test for A/B comparison of xcframework builds (macOS).
//
//   mpv_smoke <workdir> [--upgrade]
//
// Prints deterministic "key: value" lines (versions, codec/demuxer/protocol
// lists, playback of a generated WAV + CP1251 SRT exercising uchardet and the
// subtitle path). Exit code is non-zero on any hard failure.

#include <libavcodec/avcodec.h>
#include <libavcodec/bsf.h>
#include <mpv/client.h>
#include <libavformat/avformat.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libswscale/swscale.h>
#include <libswresample/swresample.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

static int failures = 0;

static void check(int cond, const char *what) {
    if (!cond) {
        printf("FAIL: %s\n", what);
        failures++;
    }
}

static int cmp_str(const void *a, const void *b) {
    return strcmp(*(char *const *)a, *(char *const *)b);
}

static void print_prop_string(mpv_handle *ctx, const char *name) {
    char *v = mpv_get_property_string(ctx, name);
    printf("%s: %s\n", name, v ? v : "(unavailable)");
    check(v != NULL, name);
    mpv_free(v);
}

// Prints a sorted, comma-joined list of `key` from a node array property.
static int print_node_list(mpv_handle *ctx, const char *prop, const char *key, const char *must_have) {
    mpv_node node;
    int found = 0;
    if (mpv_get_property(ctx, prop, MPV_FORMAT_NODE, &node) < 0 || node.format != MPV_FORMAT_NODE_ARRAY) {
        printf("%s: (unavailable)\n", prop);
        check(0, prop);
        return 0;
    }
    int n = node.u.list->num;
    char **names = calloc(n, sizeof(char *));
    for (int i = 0; i < n; i++) {
        mpv_node *e = &node.u.list->values[i];
        names[i] = "";
        if (e->format != MPV_FORMAT_NODE_MAP)
            continue;
        for (int j = 0; j < e->u.list->num; j++) {
            if (strcmp(e->u.list->keys[j], key) == 0 && e->u.list->values[j].format == MPV_FORMAT_STRING)
                names[i] = e->u.list->values[j].u.string;
        }
        if (must_have && strcmp(names[i], must_have) == 0)
            found = 1;
    }
    qsort(names, n, sizeof(char *), cmp_str);
    printf("%s (%d):", prop, n);
    for (int i = 0; i < n; i++)
        printf("%s%s", i ? "," : " ", names[i]);
    printf("\n");
    free(names);
    mpv_free_node_contents(&node);
    return found;
}

static void print_string_list(mpv_handle *ctx, const char *prop) {
    mpv_node node;
    if (mpv_get_property(ctx, prop, MPV_FORMAT_NODE, &node) < 0 || node.format != MPV_FORMAT_NODE_ARRAY) {
        printf("%s: (unavailable)\n", prop);
        check(0, prop);
        return;
    }
    int n = node.u.list->num;
    char **names = calloc(n, sizeof(char *));
    for (int i = 0; i < n; i++)
        names[i] = node.u.list->values[i].format == MPV_FORMAT_STRING ? node.u.list->values[i].u.string : "";
    qsort(names, n, sizeof(char *), cmp_str);
    printf("%s (%d):", prop, n);
    for (int i = 0; i < n; i++)
        printf("%s%s", i ? "," : " ", names[i]);
    printf("\n");
    free(names);
    mpv_free_node_contents(&node);
}

// mpv's decoder-list only covers audio/video; query libavcodec for subtitle decoders.
static void print_subtitle_decoders(void) {
    const AVCodec *c;
    void *it = NULL;
    const char *names[256];
    int n = 0, pgs = 0;
    while ((c = av_codec_iterate(&it)) && n < 256) {
        if (c->type == AVMEDIA_TYPE_SUBTITLE && av_codec_is_decoder(c)) {
            names[n++] = c->name;
            pgs |= strcmp(c->name, "pgssub") == 0;
        }
    }
    qsort(names, n, sizeof(char *), cmp_str);
    printf("lavc-subtitle-decoders (%d):", n);
    for (int i = 0; i < n; i++)
        printf("%s%s", i ? "," : " ", names[i]);
    printf("\npgssub-decoder: %s\n", pgs ? "yes" : "no");
    check(pgs, "pgssub decoder present");
    check(avcodec_find_decoder(AV_CODEC_ID_HDMV_PGS_SUBTITLE) != NULL, "HDMV PGS decoder by id");
}

// mpv's routing names and the protocols implemented by FFmpeg are distinct.
static void print_protocols(void) {
    void *it = NULL;
    const char *name, *names[256];
    int n = 0;
    while ((name = avio_enum_protocols(&it, 0))) {
        if (n == 256) {
            check(0, "protocol list overflow");
            return;
        }
        names[n++] = name;
    }
    check(n > 0, "FFmpeg protocols");
    qsort(names, n, sizeof(char *), cmp_str);
    printf("lavf-protocol-list (%d):", n);
    for (int i = 0; i < n; i++)
        printf("%s%s", i ? "," : " ", names[i]);
    printf("\n");
}

static void print_parsers(void) {
    const AVCodecParser *parser;
    void *it = NULL;
    const char *names[256];
    int n = 0;
    while ((parser = av_parser_iterate(&it))) {
        if (n == 256) {
            check(0, "parser list overflow");
            return;
        }
        names[n++] = avcodec_get_name(parser->codec_ids[0]);
    }
    check(n > 0, "parser list");
    qsort(names, n, sizeof(char *), cmp_str);
    printf("parser-list (%d):", n);
    for (int i = 0; i < n; i++)
        printf("%s%s", i ? "," : " ", names[i]);
    printf("\n");
}

static void put_le(FILE *f, uint32_t v, int bytes) {
    for (int i = 0; i < bytes; i++)
        fputc((v >> (8 * i)) & 0xff, f);
}

// 2 s of 16-bit mono 8 kHz silence.
static int write_wav(const char *path) {
    FILE *f = fopen(path, "wb");
    if (!f)
        return -1;
    uint32_t rate = 8000, samples = rate * 2, data = samples * 2;
    fwrite("RIFF", 1, 4, f);
    put_le(f, 36 + data, 4);
    fwrite("WAVEfmt ", 1, 8, f);
    put_le(f, 16, 4);
    put_le(f, 1, 2);
    put_le(f, 1, 2);
    put_le(f, rate, 4);
    put_le(f, rate * 2, 4);
    put_le(f, 2, 2);
    put_le(f, 16, 2);
    fwrite("data", 1, 4, f);
    put_le(f, data, 4);
    for (uint32_t i = 0; i < samples; i++)
        put_le(f, 0, 2);
    return fclose(f);
}

// Russian text encoded as Windows-1251 (not valid UTF-8) so mpv must detect the charset.
static int write_srt_cp1251(const char *path) {
    static const unsigned char line[] = {
        0xcf, 0xf0, 0xe8, 0xe2, 0xe5, 0xf2, 0x2c, 0x20, 0xec, 0xe8, 0xf0, 0x21, 0x20, 0xdd, 0xf2, 0xee, 0x20,
        0xf2, 0xe5, 0xf1, 0xf2, 0xee, 0xe2, 0xfb, 0xe5, 0x20, 0xf1, 0xf3, 0xe1, 0xf2, 0xe8, 0xf2, 0xf0, 0xfb,
        0x20, 0xe4, 0xeb, 0xff, 0x20, 0xef, 0xf0, 0xee, 0xe2, 0xe5, 0xf0, 0xea, 0xe8, 0x20, 0xea, 0xee, 0xe4,
        0xe8, 0xf0, 0xee, 0xe2, 0xea, 0xe8, 0x2e,
    };
    FILE *f = fopen(path, "wb");
    if (!f)
        return -1;
    for (int cue = 0; cue < 3; cue++) {
        fprintf(f, "%d\n00:00:00,%03d --> 00:00:01,%03d\n", cue + 1, cue * 100, 900 + cue * 30);
        fwrite(line, 1, sizeof(line), f);
        fputs("\n\n", f);
    }
    return fclose(f);
}

// Exercise a real Layer 2 audio path without any external media.
static int media_ops(void) {
#define OK(expr) do { if (!(expr)) { fprintf(stderr, "media: %s\n", #expr); return 0; } } while (0)
    AVFilterGraph *graph = avfilter_graph_alloc();
    AVFilterContext *src, *volume, *sink;
    OK(graph);
    OK(avfilter_graph_create_filter(&src, avfilter_get_by_name("abuffer"), "input",
        "time_base=1/16000:sample_rate=16000:sample_fmt=s16:channel_layout=mono", NULL, graph) >= 0);
    OK(avfilter_graph_create_filter(&volume, avfilter_get_by_name("volume"), "half",
        "volume=0.5:precision=fixed", NULL, graph) >= 0);
    OK(avfilter_graph_create_filter(&sink, avfilter_get_by_name("abuffersink"), "output", NULL, NULL, graph) >= 0);
    OK(avfilter_link(src, 0, volume, 0) >= 0 && avfilter_link(volume, 0, sink, 0) >= 0);
    OK(avfilter_graph_config(graph, NULL) >= 0);
    AVFrame *frame = av_frame_alloc();
    OK(frame);
    frame->format = AV_SAMPLE_FMT_S16;
    frame->sample_rate = 16000;
    av_channel_layout_default(&frame->ch_layout, 1);
    frame->nb_samples = 320;
    frame->pts = 0;
    OK(av_frame_get_buffer(frame, 0) >= 0);
    for (int i = 0; i < 320; ++i) ((int16_t *)frame->data[0])[i] = 1000;
    OK(av_buffersrc_add_frame(src, frame) >= 0);
    OK(av_buffersink_get_frame(sink, frame) >= 0 && ((int16_t *)frame->data[0])[0] == 500);
    const AVCodec *codec = avcodec_find_encoder_by_name("pcm_s16le");
    AVCodecContext *enc = avcodec_alloc_context3(codec);
    OK(codec && enc);
    enc->sample_rate = 16000;
    enc->sample_fmt = AV_SAMPLE_FMT_S16;
    enc->time_base = (AVRational){1, 16000};
    av_channel_layout_default(&enc->ch_layout, 1);
    OK(avcodec_open2(enc, codec, NULL) >= 0);
    AVFormatContext *output = NULL;
    OK(avformat_alloc_output_context2(&output, NULL, "wav", NULL) >= 0);
    AVStream *stream = avformat_new_stream(output, NULL);
    OK(stream && avcodec_parameters_from_context(stream->codecpar, enc) >= 0);
    stream->time_base = enc->time_base;
    OK(avio_open_dyn_buf(&output->pb) >= 0 && avformat_write_header(output, NULL) >= 0);
    AVPacket *packet = av_packet_alloc();
    OK(packet && avcodec_send_frame(enc, frame) >= 0 && avcodec_receive_packet(enc, packet) >= 0);
    OK(packet->size == 640 && av_interleaved_write_frame(output, packet) >= 0);
    OK(av_write_trailer(output) >= 0);
    uint8_t *bytes = NULL;
    int size = avio_close_dyn_buf(output->pb, &bytes);
    OK(size > 640 && !memcmp(bytes, "RIFF", 4) && !memcmp(bytes + 8, "WAVE", 4));
    av_free(bytes);
    av_packet_free(&packet);
    avformat_free_context(output);
    avcodec_free_context(&enc);
    av_frame_free(&frame);
    avfilter_graph_free(&graph);
    return 1;
#undef OK
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    int upgrade = argc == 2 || (argc == 3 && strcmp(argv[2], "--upgrade") == 0);
    int built = 0;
    if (!upgrade && !(argc == 3 && !strcmp(argv[2], "--baseline"))) {
        fprintf(stderr, "usage: %s <workdir>\n", argv[0]);
        return 2;
    }
    char wav[4096], srt[4096];
    snprintf(wav, sizeof(wav), "%s/smoke.wav", argv[1]);
    snprintf(srt, sizeof(srt), "%s/smoke.srt", argv[1]);
    check(write_wav(wav) == 0, "write wav");
    check(write_srt_cp1251(srt) == 0, "write srt");

    unsigned long api = mpv_client_api_version();
    printf("client-api-version: %lu.%lu\n", api >> 16, api & 0xffff);

    check((api >> 16) == 2 && api == MPV_CLIENT_API_VERSION, "matching client API 2.x");
    check(avcodec_version() == LIBAVCODEC_VERSION_INT, "matching avcodec headers");
    const char *licenses[] = {avcodec_license(), avformat_license(), avutil_license(),
                              avfilter_license(), swscale_license(), swresample_license()};
    for (size_t i = 0; i < sizeof(licenses)/sizeof(*licenses); i++)
        check(strcmp(licenses[i], "LGPL version 3 or later") == 0, "FFmpeg LGPLv3");
    printf("ffmpeg-license: %s\n", licenses[0]);

    mpv_handle *ctx = mpv_create();
    check(ctx != NULL, "mpv_create");
    if (!ctx)
        return 1;
    mpv_set_option_string(ctx, "config", "no");
    mpv_set_option_string(ctx, "terminal", "no");
    mpv_set_option_string(ctx, "vo", "null");
    mpv_set_option_string(ctx, "ao", "null");
    mpv_set_option_string(ctx, "sub-codepage", "auto");
    mpv_set_option_string(ctx, "sub-files", srt);
    check(mpv_request_log_messages(ctx, "v") >= 0, "request charset logs");
    if (mpv_initialize(ctx) < 0) {
        check(0, "mpv_initialize");
        mpv_destroy(ctx);
        return 1;
    }
    puts("mpv_create: OK\nmpv_initialize: OK");
    if (upgrade) {
        check(media_ops(), "volume, PCM encoder and WAV muxer");
        check(api == 0x00020006, "Client API 2.6");
        mpv_handle *client = mpv_create_client(ctx, "cue");
        check(client != NULL, "cue client");
        if (client) {
            mpv_wakeup(client);
            mpv_wait_event(client, 0);
            mpv_destroy(client);
        }
#define MATCH(lib, LIB, major) check(lib##_version() == LIB##_VERSION_INT && (lib##_version() >> 16) == major, #lib)
        MATCH(avcodec, LIBAVCODEC, 63);
        MATCH(avformat, LIBAVFORMAT, 63);
        MATCH(avutil, LIBAVUTIL, 61);
        MATCH(avfilter, LIBAVFILTER, 12);
        MATCH(swscale, LIBSWSCALE, 10);
        MATCH(swresample, LIBSWRESAMPLE, 7);
        void *iter = NULL;
        const AVCodec *codec;
        while ((codec = av_codec_iterate(&iter)))
            printf("registered %s %s\n", av_codec_is_encoder(codec) ? "encoder" : "decoder", codec->name);
        iter = NULL;
        const AVFilter *filter;
        while ((filter = av_filter_iterate(&iter)))
            printf("registered filter %s\n", filter->name);
        iter = NULL;
        const AVOutputFormat *mux;
        while ((mux = av_muxer_iterate(&iter)))
            printf("registered muxer %s\n", mux->name);
        iter = NULL;
        const AVBitStreamFilter *bsf;
        while ((bsf = av_bsf_iterate(&iter)))
            printf("registered bsf %s\n", bsf->name);
        char *version = mpv_get_property_string(ctx, "mpv-version");
        check(version && strcmp(version, "mpv v0.42.0") == 0, "mpv v0.42.0");
        mpv_free(version);
        check(strcmp(av_version_info(), "n9.1") == 0, "FFmpeg n9.1");
        check(avfilter_get_by_name("aresample") != NULL, "aresample filter");
        check(av_find_input_format("amr") != NULL, "amr demuxer");
    }

    print_prop_string(ctx, "mpv-version");
    print_prop_string(ctx, "ffmpeg-version");
    print_prop_string(ctx, "libass-version");
    print_node_list(ctx, "decoder-list", "driver", NULL);
    print_subtitle_decoders();
    print_parsers();
    print_protocols();
    print_node_list(ctx, "encoder-list", "driver", NULL);
    print_string_list(ctx, "demuxer-lavf-list");
    print_string_list(ctx, "protocol-list");

    const char *cmd[] = {"loadfile", wav, NULL};
    check(mpv_command(ctx, cmd) >= 0, "loadfile");

    char charset[256] = "(none)", sub_text[1024] = "";
    int loaded = 0, ended = 0;
    check(mpv_observe_property(ctx, 1, "sub-text", MPV_FORMAT_STRING) >= 0, "observe sub-text");
    while (!ended) {
        mpv_event *ev = mpv_wait_event(ctx, 10);
        if (ev->event_id == MPV_EVENT_NONE) {
            check(0, "timeout waiting for playback");
            break;
        }
        if (ev->event_id == MPV_EVENT_LOG_MESSAGE) {
            mpv_event_log_message *m = ev->data;
            if (strstr(m->text, "built on Jan  1 1980 00:00:00")) built = 1;
            const char *p = strstr(m->text, "Using subtitle charset: ");
            if (p) {
                snprintf(charset, sizeof(charset), "%s", p + strlen("Using subtitle charset: "));
                charset[strcspn(charset, "\n")] = 0;
            }
        } else if (ev->event_id == MPV_EVENT_FILE_LOADED) {
            loaded = 1;
            char *format = mpv_get_property_string(ctx, "file-format");
            check(format && strcmp(format, "wav") == 0, "WAV playback");
            mpv_free(format);
            print_prop_string(ctx, "file-format");
            print_prop_string(ctx, "track-list/count");
            print_prop_string(ctx, "track-list/0/codec");
            print_prop_string(ctx, "track-list/1/type");
            print_prop_string(ctx, "track-list/1/codec");
        } else if (ev->event_id == MPV_EVENT_PROPERTY_CHANGE) {
            mpv_event_property *pr = ev->data;
            if (!sub_text[0] && pr->format == MPV_FORMAT_STRING && *(char **)pr->data && **(char **)pr->data)
                snprintf(sub_text, sizeof(sub_text), "%s", *(char **)pr->data);
        } else if (ev->event_id == MPV_EVENT_END_FILE) {
            mpv_event_end_file *ef = ev->data;
            printf("end-file-reason: %d error: %d\n", ef->reason, ef->error);
            check(ef->reason == MPV_END_FILE_REASON_EOF && !ef->error, "playback reached EOF");
            ended = 1;
        }
    }
    printf("file-loaded: %s\n", loaded ? "yes" : "no");
    printf("sub-charset-detected: %s\n", charset);
    printf("first-sub-text: %s\n", sub_text[0] ? sub_text : "(none)");
    if (upgrade) check(built, "deterministic built on timestamp");
    check(ended, "playback ended");
    check(loaded, "file loaded");
    check(strcasecmp(charset, "WINDOWS-1251") == 0 || strcasecmp(charset, "CP1251") == 0,
          "uchardet detected Windows-1251");
    check(strncmp(sub_text, "Привет, мир!", strlen("Привет, мир!")) == 0, "subtitle decoded to UTF-8");

    mpv_terminate_destroy(ctx);
    printf("result: %s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
