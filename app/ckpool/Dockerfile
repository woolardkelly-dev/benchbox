# ckpool, Con Kolivas' solo mining pool, built from a pinned commit of its source (he publishes source only).
FROM debian:trixie-slim AS build
ARG CKPOOL_COMMIT=c7f288b121c8c25bb48a3dab3a2b46a42afa802c
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends build-essential yasm autoconf automake libtool \
      pkgconf libzmq3-dev git ca-certificates >/dev/null \
 && git clone -q https://bitbucket.org/ckolivas/ckpool.git /src && cd /src && git checkout -q "$CKPOOL_COMMIT" \
 && ./autogen.sh >/dev/null && ./configure -q --without-ckdb >/dev/null && make -j"$(nproc)" -s >/dev/null

FROM debian:trixie-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libzmq5 >/dev/null && rm -rf /var/lib/apt/lists/* \
 && useradd -r -u 1500 ckpool && mkdir -p /logs /tmp/ckpool && chown ckpool /logs /tmp/ckpool
COPY --from=build /src/src/ckpool /usr/local/bin/ckpool
USER ckpool
EXPOSE 3333
# -B solo mode: each miner's login is the address a block it finds pays, with no pool cut
ENTRYPOINT ["ckpool", "-B", "-c", "/config/ckpool.conf", "-s", "/tmp/ckpool"]
