#include <libavformat/avformat.h>
#include <libavutil/opt.h>
#include <stdio.h>
#include <string.h>
#define CHECK(c)                                                               \
  do {                                                                         \
    if (!(c)) {                                                                \
      fprintf(stderr, "fail line %d %s\n", __LINE__, #c);                      \
      return 1;                                                                \
    }                                                                          \
  } while (0)
// n9.1 ffio_copy_url_options omits ca_file. Model the Layer 2 consumer's
// per-open policy explicitly, including crypto+https and nested HLS keys.
static int secure_open(AVFormatContext *ctx, AVIOContext **pb, const char *url,
                       int flags, AVDictionary **opts) {
  int ret = av_dict_set(opts, "tls_verify", "1", 0);
  if (ret < 0) return ret;
  ret = av_dict_set(opts, "ca_file", ctx->opaque, 0);
  if (ret < 0) return ret;
  return avio_open2(pb, url, flags, &ctx->interrupt_callback, opts);
}

static int cancelled(void *opaque) {
  return 1;
}

int main(int argc, char **argv) {
  av_log_set_level(AV_LOG_WARNING);
  AVDictionary *opts = NULL;
  CHECK(argc == 3);
  char *mode = argv[1], *url = argv[2];
  if (!strcmp(mode, "cancel")) {
    AVIOInterruptCB interrupt = {cancelled, NULL};
    AVIOContext *io = NULL;
    CHECK(avio_open2(&io, url, AVIO_FLAG_READ, &interrupt, NULL) == AVERROR_EXIT);
    return 0;
  }
  if (!strcmp(mode, "mp4")) {
    AVFormatContext *s = NULL;
    AVPacket *packet = av_packet_alloc();
    CHECK(avformat_open_input(&s, url, NULL, NULL) >= 0);
    AVRational tb = s->streams[0]->time_base;
    CHECK(av_seek_frame(s, 0, av_rescale_q(8, (AVRational){1, 1}, tb), AVSEEK_FLAG_BACKWARD) >= 0);
    CHECK(av_read_frame(s, packet) >= 0 && packet->pts * av_q2d(tb) == 8);
    av_packet_free(&packet);
    avformat_close_input(&s);
    return 0;
  }
  if (!strcmp(mode, "tls") || !strcmp(mode, "untrusted")) {
    AVFormatContext *s = avformat_alloc_context();
    CHECK(s);
    s->opaque = !strcmp(mode, "tls") ? "server.crt" : "other.crt";
    s->io_open = secure_open;
    AVPacket *packet = av_packet_alloc();
    int result = avformat_open_input(&s, url, NULL, &opts);
    av_dict_free(&opts);
    if (!strcmp(mode, "tls")) {
      CHECK(result >= 0);
      CHECK(av_read_frame(s, packet) >= 0);
      avformat_close_input(&s);
    } else {
      CHECK(result < 0);
    }
    av_packet_free(&packet);
    return 0;
  }
  if (!strcmp(mode, "dash") || !strcmp(mode, "linear") ||
      !strcmp(mode, "multi") || !strcmp(mode, "live")) {
    AVFormatContext *s = NULL;
    AVPacket *p = av_packet_alloc();
    CHECK(avformat_open_input(&s, url, NULL, NULL) >= 0);
    if (strcmp(mode, "dash")) {
      int count = 0;
      while (av_read_frame(s, p) >= 0) {
        count++;
        av_packet_unref(p);
        if (strcmp(mode, "multi") && count == 5)
          break;
      }
      CHECK(count == (!strcmp(mode, "multi") ? 200 : 5));
      if (!strcmp(mode, "live"))
        CHECK(av_seek_frame(s, 0, 0, 0) < 0);
      av_packet_free(&p);
      avformat_close_input(&s);
      return 0;
    }
    CHECK(s->nb_streams == 2);
    for (int i = 0; i < 3; i++) {
      int selected = i % 2;
      int target = i == 1 ? 2 : 8;
      s->streams[selected]->discard = AVDISCARD_DEFAULT;
      s->streams[1 - selected]->discard = AVDISCARD_ALL;
      AVRational tb = s->streams[selected]->time_base;
      CHECK(av_seek_frame(s, selected,
                          av_rescale_q(target, (AVRational){1, 1}, tb),
                          AVSEEK_FLAG_BACKWARD) >= 0);
      CHECK(av_read_frame(s, p) >= 0);
      fprintf(stderr, "seek %d stream %d got %.3f\n", target, p->stream_index,
              p->pts * av_q2d(tb));
      CHECK(p->stream_index == selected && p->pts * av_q2d(tb) >= target - 1 &&
            p->pts * av_q2d(tb) <= target + 0.1);
      av_packet_unref(p);
    }
    av_packet_free(&p);
    avformat_close_input(&s);
    return 0;
  }
  AVIOContext *io = NULL;
  unsigned char buf[65536];
  int range = !strcmp(mode, "range"), bad = !strcmp(mode, "bad");
  if (strstr(url, "explicit")) {
    av_dict_set(&opts, "headers", "rAnGe:bytes=0-\r\nAccept-Encoding: zstd\r\n",
                0);
    av_dict_set(&opts, "seekable", "0", 0);
  } else if (range || bad)
    av_dict_set(&opts, "headers",
                "aCCept-Encoding: br, zstd\r\nX-Check: yes\r\n", 0);
  else
    av_dict_set(&opts, "seekable", "0", 0);
  int ret = avio_open2(&io, url, AVIO_FLAG_READ, NULL, &opts);
  av_dict_free(&opts);
  if (bad) {
    CHECK(ret < 0);
    return 0;
  }
  CHECK(ret >= 0);
  if (strstr(url, "explicit")) {
    CHECK(avio_read(io, buf, 32) == 32);
    avio_closep(&io);
    return 0;
  }
  if (range) {
    int64_t v = 0;
    CHECK(av_opt_get_int(io, "verified_range", AV_OPT_SEARCH_CHILDREN, &v) >=
              0 &&
          v);
    CHECK(avio_seek(io, 750000, SEEK_SET) == 750000);
    CHECK(avio_read(io, buf, 32) == 32);
    for (int i = 0; i < 32; i++)
      CHECK(buf[i] == (750000 + i) % 251);
  } else {
    CHECK(!io->seekable);
    int total = 0;
    while ((ret = avio_read(io, buf, sizeof(buf))) > 0) {
      for (int i = 0; i < ret; i++)
        CHECK(buf[i] == (total + i) % 251);
      total += ret;
    }
    if (!strcmp(mode, "trunc"))
      CHECK(ret < 0 && ret != AVERROR_EOF);
    else
      CHECK(total == 1004000 && ret == AVERROR_EOF);
  }
  avio_closep(&io);
  return 0;
}
