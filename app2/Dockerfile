FROM python:3.12-alpine

# Keep application files in a dedicated directory, not the filesystem root.
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy only this service's executable; HTML is supplied by the read-only mount.
COPY app2.py ./

RUN addgroup -S www && adduser -S -G www www
USER www:www

ENV PYTHONUNBUFFERED=1
EXPOSE 8080
ENTRYPOINT [ "python3" ]
# Start app2, not the absent app1.py from the other image.
CMD [ "app2.py" ]
