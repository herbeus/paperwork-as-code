FROM node:24-slim
RUN npm install -g @bitwarden/cli@2026.11.2 && npm cache clean --force
COPY start.sh /start.sh
USER node
CMD ["bash", "/start.sh"]
