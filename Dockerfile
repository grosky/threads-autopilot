FROM python:3.12-slim
WORKDIR /app
RUN mkdir -p /data && chown 10001:10001 /data && chmod 700 /data
COPY LICENSE app.py scheduler.py agents.py accounts.py ./
COPY web/ ./web/
COPY examples/drafts.json ./examples/
USER 10001:10001
ENTRYPOINT ["python","-B","-u","app.py"]
CMD ["--container","--connect","--port","8765","--data","/data","--no-browser"]
