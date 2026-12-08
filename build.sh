#!/usr/bin/env bash
# Render build script: install packages, collect static files, migrate and seed the hosted database.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_allergens
python manage.py seed_rules
python manage.py seed_demo
