FROM postgres:16-alpine

ENV POSTGRES_DB=servidores_db
ENV POSTGRES_USER=admin_executivo
ENV POSTGRES_PASSWORD=senha_segura
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

COPY init.sql /docker-entrypoint-initdb.d/01-init.sql

EXPOSE 5432
