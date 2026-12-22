FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default: run the analysis and print the recommendation
CMD ["python", "-m", "src.analyze"]
