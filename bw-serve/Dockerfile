FROM node:24.24.0-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
RUN npm install -g @bitwarden/cli@2026.11.2 && npm cache clean --force
COPY start.sh /start.sh
USER node
CMD ["bash", "/start.sh"]
