// Narrow POSIX and libdave C ABI for QQ. Each handle belongs to one call and thread.
#include <arpa/inet.h>
#include <dave/dave.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

_Static_assert(sizeof(uintptr_t) <= sizeof(uint64_t), "QQ byte address width");

typedef struct qqcord_media {
    int fd;
    bool failed, active;
    uint64_t user;
    uint32_t ssrc;
    DAVESessionHandle session;
    DAVEEncryptorHandle encryptor;
    DAVEKeyRatchetHandle pending;
    uint64_t transition;
} qqcord_media;

// Report failure without logging voice credentials, frames or MLS messages.
static void failed(const char *source, const char *reason, void *ctx) {
    (void)source;
    (void)reason;
    ((qqcord_media *)ctx)->failed = true;
}

// The default libdave sink prints MLS traffic to stdout even in release builds.
static void quiet(DAVELoggingSeverity severity, const char *file, int line, const char *message) {
    (void)severity;
    (void)file;
    (void)line;
    (void)message;
}

void qqcord_voice_close(uint64_t handle) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (m->fd >= 0) close(m->fd);
    if (m->pending) daveKeyRatchetDestroy(m->pending);
    if (m->encryptor) daveEncryptorDestroy(m->encryptor);
    if (m->session) daveSessionDestroy(m->session);
    free(m);
}

bool qqcord_voice_create(qqcord_media **out) {
    daveSetLogSinkCallback(quiet);
    if (daveMaxSupportedProtocolVersion() < 1) return false;
    qqcord_media *m = calloc(1, sizeof(*m));
    if (!m) return false;
    m->fd = -1;
    m->session = daveSessionCreate(NULL, NULL, failed, m);
    m->encryptor = daveEncryptorCreate();
    if (!m->session || !m->encryptor) {
        qqcord_voice_close((uintptr_t)m);
        return false;
    }
    daveEncryptorSetPassthroughMode(m->encryptor, false);
    *out = m;
    return true;
}

bool qqcord_udp_connect(uint64_t handle, uint64_t host, uint64_t len, uint64_t port) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    char ip[INET6_ADDRSTRLEN];
    if (m->fd >= 0 || !len || len >= sizeof(ip) || !port || port > 65535) return false;
    memcpy(ip, (const void *)(uintptr_t)host, len);
    if (memchr(ip, 0, len)) return false;
    ip[len] = 0;
    struct sockaddr_in v4 = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port) };
    struct sockaddr_in6 v6 = { .sin6_family = AF_INET6, .sin6_port = htons((uint16_t)port) };
    const struct sockaddr *target;
    socklen_t size;
    if (inet_pton(AF_INET, ip, &v4.sin_addr) == 1) {
        target = (const struct sockaddr *)&v4;
        size = sizeof(v4);
    } else if (inet_pton(AF_INET6, ip, &v6.sin6_addr) == 1) {
        target = (const struct sockaddr *)&v6;
        size = sizeof(v6);
    } else return false;
    int fd = socket(target->sa_family, SOCK_DGRAM, 0);
    if (fd < 0) return false;
    // A connected UDP socket only receives replies from the negotiated peer.
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0 || connect(fd, target, size) < 0) {
        close(fd);
        return false;
    }
    m->fd = fd;
    return true;
}

bool qqcord_udp_send(uint64_t handle, uint64_t addr, uint64_t n) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (m->fd < 0 || n == 0 || n > 65507) return false;
    ssize_t sent;
    do {
        sent = send(m->fd, (const void *)(uintptr_t)addr, n, MSG_DONTWAIT);
    } while (sent < 0 && errno == EINTR);
    return sent == (ssize_t)n;
}

int64_t qqcord_udp_receive(uint64_t handle, uint64_t addr, uint64_t n, uint64_t wait_ms) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (m->fd < 0 || !n || wait_ms > INT32_MAX) return -1;
    if (wait_ms) {
        struct pollfd p = { .fd = m->fd, .events = POLLIN };
        int ready = poll(&p, 1, (int)wait_ms);
        if (ready <= 0) return ready < 0 && errno != EINTR ? -1 : 0;
    }
    ssize_t count = recv(m->fd, (void *)(uintptr_t)addr, n, MSG_DONTWAIT);
    if (count < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return 0;
    return count;
}

static const char *user_id(uint64_t id, char buf[21]) {
    snprintf(buf, 21, "%" PRIu64, id);
    return buf;
}

// QQ owns one decryptor per recognized user and drops it on disconnect.
bool qqcord_recognize(uint64_t handle, uint64_t id, bool connected, DAVEDecryptorHandle *out) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    char buf[21];
    if (connected) {
        *out = daveDecryptorCreate();
        if (!*out) return false;
        daveSessionAddRecognizedUser(m->session, user_id(id, buf));
    } else {
        daveSessionRemoveRecognizedUser(m->session, user_id(id, buf));
    }
    return true;
}

void qqcord_drop_peer(uint64_t peer) {
    daveDecryptorDestroy((DAVEDecryptorHandle)(uintptr_t)peer);
}

void qqcord_release(uint64_t addr) {
    daveFree((void *)(uintptr_t)addr);
}

int64_t qqcord_key_package(uint64_t handle, uint64_t user, uint64_t channel,
                           uint64_t ssrc, uint64_t *addr) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!user || !channel || !ssrc || ssrc > UINT32_MAX) return -1;
    if (m->pending) daveKeyRatchetDestroy(m->pending);
    m->pending = NULL;
    m->active = false;
    m->failed = false;
    m->user = user;
    m->ssrc = (uint32_t)ssrc;
    char buf[21];
    daveSessionInit(m->session, 1, channel, user_id(user, buf));
    daveEncryptorAssignSsrcToCodec(m->encryptor, m->ssrc, DAVE_CODEC_OPUS);
    uint8_t *key = NULL;
    size_t n = 0;
    daveSessionGetMarshalledKeyPackage(m->session, &key, &n);
    *addr = (uintptr_t)key;
    return m->failed || !key || !n ? -1 : (int64_t)n;
}

bool qqcord_external(uint64_t handle, uint64_t data, uint64_t n) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!n) return false;
    m->failed = false;
    daveSessionSetExternalSender(m->session, (const uint8_t *)(uintptr_t)data, n);
    return !m->failed;
}

int64_t qqcord_proposals(uint64_t handle, uint64_t data, uint64_t n, uint64_t *addr) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!n) return -1;
    uint8_t *response = NULL;
    size_t len = 0;
    m->failed = false;
    daveSessionProcessProposals(m->session, (const uint8_t *)(uintptr_t)data, n, &response, &len);
    *addr = (uintptr_t)response;
    return m->failed ? -1 : (int64_t)len;
}

// Install receivers before acknowledging a transition. The sender waits for Execute.
int64_t qqcord_prepare(uint64_t handle, uint64_t id, bool welcome, uint64_t data, uint64_t n) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!n || !m->user || id > UINT16_MAX || m->pending) return -1;
    const uint8_t *body = (const uint8_t *)(uintptr_t)data;
    if (welcome) {
        DAVEWelcomeResultHandle result = daveSessionProcessWelcome(m->session, body, n);
        if (!result) return -1;
        daveWelcomeResultDestroy(result);
    } else {
        DAVECommitResultHandle result = daveSessionProcessCommit(m->session, body, n);
        if (!result) return -1;
        bool invalid = daveCommitResultIsFailed(result);
        bool ignored = daveCommitResultIsIgnored(result);
        daveCommitResultDestroy(result);
        if (ignored) return 0;
        if (invalid) return -1;
    }
    char buf[21];
    m->pending = daveSessionGetKeyRatchet(m->session, user_id(m->user, buf));
    m->transition = id;
    return m->pending ? 1 : -1;
}

bool qqcord_receive_key(uint64_t handle, uint64_t user, uint64_t peer) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    char buf[21];
    DAVEKeyRatchetHandle key = daveSessionGetKeyRatchet(m->session, user_id(user, buf));
    if (!key) {
        daveKeyRatchetDestroy(m->pending);
        m->pending = NULL;
        return false;
    }
    daveDecryptorTransitionToKeyRatchet((DAVEDecryptorHandle)(uintptr_t)peer, key);
    daveKeyRatchetDestroy(key);
    return true;
}

bool qqcord_activate(uint64_t handle, uint64_t id) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!m->pending || m->transition != id) return false;
    daveEncryptorSetKeyRatchet(m->encryptor, m->pending);
    daveKeyRatchetDestroy(m->pending);
    m->pending = NULL;
    m->active = daveEncryptorHasKeyRatchet(m->encryptor);
    return m->active;
}

uint64_t qqcord_encrypt(uint64_t handle, uint64_t data, uint64_t n, uint64_t out, uint64_t cap) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!n || n > 1275 || !m->active) return 0;
    if (daveEncryptorGetMaxCiphertextByteSize(m->encryptor, DAVE_MEDIA_TYPE_AUDIO, n) > cap) return 0;
    size_t written = 0;
    DAVEEncryptorResultCode rc = daveEncryptorEncrypt(m->encryptor, DAVE_MEDIA_TYPE_AUDIO, m->ssrc,
        (const uint8_t *)(uintptr_t)data, n, (uint8_t *)(uintptr_t)out, cap, &written);
    return rc == DAVE_ENCRYPTOR_RESULT_CODE_SUCCESS && written > n && written <= cap ? written : 0;
}

uint64_t qqcord_decrypt(uint64_t handle, uint64_t peer, uint64_t data, uint64_t n,
                        uint64_t out, uint64_t cap) {
    qqcord_media *m = (qqcord_media *)(uintptr_t)handle;
    if (!n || n > 2048 || n > cap || !m->active) return 0;
    size_t written = 0;
    DAVEDecryptorResultCode rc = daveDecryptorDecrypt((DAVEDecryptorHandle)(uintptr_t)peer,
        DAVE_MEDIA_TYPE_AUDIO, (const uint8_t *)(uintptr_t)data, n,
        (uint8_t *)(uintptr_t)out, cap, &written);
    return rc == DAVE_DECRYPTOR_RESULT_CODE_SUCCESS && written <= n && written <= 1275 ? written : 0;
}
