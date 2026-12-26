#include <openssl/evp.h>
// For controlled slot substitutions. Hash observable inputs to this
// rasterizer, including resource requests, packets and actor provenance.
// The slot comparison keeps an identical seed, pilot and combat result.
struct Signature {
  EVP_MD_CTX *ctx = nullptr;
  const char *path = nullptr;
  FILE *keys = nullptr;
  EVP_MD_CTX *assets = nullptr, *frame_ctx = nullptr;
  void start() {
    path = getenv("SIGNATURE");
    if (const char *dest = getenv("IMAGE_KEYS")) {
      keys = fopen(dest, "wb");
      assets = EVP_MD_CTX_new();
      frame_ctx = EVP_MD_CTX_new();
      if (!keys || !assets || !frame_ctx || EVP_DigestInit_ex(assets, EVP_sha256(), nullptr) != 1)
        abort();
    }
    if (!path)
      return;
    ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr) != 1)
      abort();
  }
  void put(const void *p, size_t n) {
    if (EVP_DigestUpdate(ctx, p, n) != 1)
      abort();
  }
  void request(u32 id, u32 offset, u32 size, u32 dst) {
    if (id == 18)
      return;
    u32 words[] = {0x7265736f, id, offset, size, dst};
    if (ctx)
      put(words, sizeof(words));
    if (assets && EVP_DigestUpdate(assets, words, sizeof(words)) != 1)
      abort();
  }
  void close() {
    if (keys) {
      fclose(keys);
      EVP_MD_CTX_free(assets);
      EVP_MD_CTX_free(frame_ctx);
    }
    if (!ctx)
      return;
    unsigned char sig[EVP_MAX_MD_SIZE];
    unsigned size;
    if (EVP_DigestFinal_ex(ctx, sig, &size) != 1 || size != 32)
      abort();
    FILE *f = fopen(path, "w");
    if (!f)
      abort();
    for (unsigned i = 0; i < size; i++)
      fprintf(f, "%02x", sig[i]);
    fputc('\n', f);
    fclose(f);
    EVP_MD_CTX_free(ctx);
    ctx = nullptr;
  }
} signature;
