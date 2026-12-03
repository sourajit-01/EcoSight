FROM python:3.12-slim
RUN pip install --no-cache-dir "mlflow>=3,<4" "psycopg[binary]>=3.2,<4"
WORKDIR /mlflow
RUN mkdir artifacts
EXPOSE 5000
CMD ["mlflow","server","--host","0.0.0.0","--port","5000","--serve-artifacts","--artifacts-destination","/mlflow/artifacts","--allowed-hosts","127.0.0.1,localhost"]
