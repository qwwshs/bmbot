ARG BASE_IMAGE=local/snowluma:pre-node-22.23.4-20261021
FROM ${BASE_IMAGE}

USER root
COPY node-runtime.tar /tmp/node-runtime.tar
RUN echo 'e8c794272d7ba8ac5d3efddda7778303a3aa5234310cc66a60323af4e4cf5747  /tmp/node-runtime.tar' | sha256sum -c - \
    && tar -xf /tmp/node-runtime.tar -C /usr/local --strip-components=1 --no-same-owner \
    && setcap cap_sys_ptrace+ep /usr/local/bin/node \
    && sed -i '/^x11vnc -storepasswd/i if [ -s "${SNOWLUMA_DATA}/config/vnc-password" ]; then VNC_PASSWD="$(cat "${SNOWLUMA_DATA}/config/vnc-password")"; fi' /root/start.sh \
    && rm /tmp/node-runtime.tar
ENV NODE_VERSION=22.23.4
