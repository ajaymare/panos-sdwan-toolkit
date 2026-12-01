FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx openssl curl unzip gnupg \
    && rm -rf /var/lib/apt/lists/*

# Install Terraform
RUN curl -fsSL https://releases.hashicorp.com/terraform/1.9.8/terraform_1.9.8_linux_amd64.zip -o /tmp/terraform.zip \
    && unzip /tmp/terraform.zip -d /usr/local/bin/ \
    && rm /tmp/terraform.zip \
    && terraform version

ENV MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt ansible-core>=2.16

COPY . .

RUN mkdir -p /tmp/reports /app/rag_data/pdfs /app/rag_data/chroma

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY start.sh /start.sh
RUN chmod +x /start.sh

EXPOSE 8080 9443

CMD ["/start.sh"]
