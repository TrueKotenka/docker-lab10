FROM nginx:alpine

# Replace the expired example pair with a valid, lab-only localhost pair.
# No package download is needed inside the nginx build stage.
COPY localhost.crt /etc/nginx/certs/localhost.crt
COPY localhost.key /etc/nginx/certs/localhost.key
RUN chmod 600 /etc/nginx/certs/localhost.key

# Replace the image's default server configuration.
COPY nginx.conf /etc/nginx/conf.d/default.conf
