FROM postgres:16-alpine

RUN apk add --no-cache tzdata \
    && cp /usr/share/zoneinfo/Europe/Madrid /etc/localtime \
    && echo Europe/Madrid > /etc/timezone

COPY backup-crontab /etc/crontabs/root
COPY backup.sh /scripts/backup.sh

RUN chmod 0755 /scripts/backup.sh

CMD ["busybox", "crond", "-f", "-d", "2", "-c", "/etc/crontabs"]