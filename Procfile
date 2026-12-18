release: python manage.py migrate --noinput && python manage.py collectstatic --noinput
web: gunicorn food_scanner_app.wsgi:application --bind 0.0.0.0:$PORT