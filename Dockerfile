FROM python:3.12-slim
# TeX Live from Debian. texlive-xetex is for Awesome-CV; lmodern and tex-gyre are fonts the templates use.
# The few extra fonts the open-source templates need (Font Awesome 5, Roboto, Lato, Source Sans Pro)
# are bundled in ./texmf so we don't have to install the 600 MB texlive-fonts-extra package.
RUN apt-get update && apt-get install -y --no-install-recommends \
      texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended texlive-lang-german \
      texlive-xetex lmodern tex-gyre \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
