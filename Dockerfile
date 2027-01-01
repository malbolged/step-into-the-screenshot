FROM debian:trixie-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  tigervnc-standalone-server novnc openbox xdotool wmctrl x11-xserver-utils imagemagick procps sudo curl ca-certificates \
  python3 python3-aiohttp python3-numpy python3-opencv python3-pil \
  libreoffice-calc libreoffice-writer libreoffice-impress libreoffice-gtk3 chromium mousepad thunar xfce4-terminal tmux evince \
  dbus-x11 adwaita-icon-theme fonts-dejavu fonts-liberation fonts-noto-color-emoji git sqlite3 \
  && rm -rf /var/lib/apt/lists/*
RUN useradd -m -s /bin/bash sam
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  dbus libglib2.0-bin x11-utils iproute2 python3-uno xfconf python3-openpyxl python3-qrcode tini && rm -rf /var/lib/apt/lists/*
COPY seed /seed
RUN python3 /seed/make.py
COPY app /app
COPY web /web
RUN chmod +x /app/ns.sh && mkdir -p /data /run/desk
ENV PORT=8080 MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=67108864
EXPOSE 8080
ENTRYPOINT ["/usr/bin/tini","--","python3","/app/server.py"]
