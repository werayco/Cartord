.PHONY: build-all build-auth-service build-inventory-service build-notification-service build-order-service build-search-service build-user-service k8s-debezium-forward k8s-debezium-register k8s-init-image k8s-init init-accounts

IMAGE_REPO ?= werayco
TOPIC ?= inventory
PARTITIONS ?= 3
REPLICATION ?= 1
NETWORK ?= mynet
INIT_IMAGE ?= python:3.12-slim

k8s-secret:
	kubectl create secret generic cartord-secrets --from-env-file=shared/compose_files/.env.k8s -n cartord --dry-run=client -o yaml | kubectl apply -f -

k8s-debezium-forward:
	kubectl port-forward -n cartord svc/debezium-connect 8083:8083

k8s-debezium-register:
	kubectl create -f k8s/jobs/debezium-register.yaml

k8s-init:
	docker build -t $(IMAGE_REPO)/cartord-init:latest -f shared/init_scripts/Dockerfile .
	minikube image load $(IMAGE_REPO)/cartord-init:latest
	kubectl create -f k8s/jobs/debezium-register.yaml
	kubectl create -f k8s/jobs/seed-and-topics.yaml

k8s:
	helm upgrade --install cartord ./k8s --namespace cartord -f ./k8s/values-dev.yaml --create-namespace

init:

	docker run --rm --network $(NETWORK) -e PYTHONDONTWRITEBYTECODE=1 -v "$(CURDIR)/shared:/app/shared:ro" -w /app python:3.12-slim sh -c "pip install -q --no-cache-dir --root-user-action=ignore -r shared/init_scripts/requirements.txt && python -m shared.init_scripts.debezium_setup && python -m shared.init_scripts.seed && python -m shared.init_scripts.create_topics"

gen:
	python -c "import secrets; print(secrets.token_urlsafe(64))"

KEYS_DIR := shared/keys

gen-secret:
	python -c "import secrets; print(secrets.token_urlsafe(64))"

auth:
	docker logs -f auth_service

init-accounts:
	docker exec -it auth_service python -m app.services.run_script

payment:
	docker logs -f payment_service

inventory:
	docker logs -f inventory_service

notification:
	docker logs -f notification_service

order:
	docker logs -f order_service

search:
	docker logs -f search_service

db:
	docker logs -f cartord-pg

kf:
	docker logs -f cartord-kf

ai:
	docker logs -f ai_service

dz:
	docker logs -f cartord-dz

build-auth-service:
	docker build -t $(IMAGE_REPO)/auth-service:latest ./services/auth_service

build-inventory-service:
	docker build -t $(IMAGE_REPO)/inventory-service:latest ./services/inventory_service

build-notification-service:
	docker build -t $(IMAGE_REPO)/notification-service:latest ./services/notification_service

build-order-service:
	docker build -t $(IMAGE_REPO)/order-service:latest ./services/order_service

build-search-service:
	docker build -t $(IMAGE_REPO)/search-service:latest ./services/search_service

build-payment-service:
	docker build -t $(IMAGE_REPO)/payment-service:latest ./services/payment_service

build-ai-service:
	docker build -t $(IMAGE_REPO)/ai-service:latest ./services/ai_service

build-all: build-auth-service build-inventory-service build-notification-service build-order-service build-search-service build-payment-service build-ai-service

push-all:
	docker push $(IMAGE_REPO)/auth-service:latest
	docker push $(IMAGE_REPO)/inventory-service:latest
	docker push $(IMAGE_REPO)/notification-service:latest
	docker push $(IMAGE_REPO)/order-service:latest
	docker push $(IMAGE_REPO)/search-service:latest
	docker push $(IMAGE_REPO)/ai-service:latest
	docker push $(IMAGE_REPO)/payment-service:latest
	docker push $(IMAGE_REPO)/cartord-init:latest

run:
	docker-compose -f shared/compose_files/docker-compose.yml up -d
	docker-compose -f shared/compose_files/services.docker-compose.yml up -d

services-all:
	docker-compose -f shared/compose_files/services.docker-compose.yml up --build -d

rebuild:
	docker-compose -f shared/compose_files/services.docker-compose.yml up --build $(SERVICE_NAME) -d

recreate:
	docker-compose -f shared/compose_files/services.docker-compose.yml up $(SERVICE_NAME) --force-recreate -d 

recreate-all:
	docker-compose -f shared/compose_files/docker-compose.yml up --force-recreate -d
	docker-compose -f shared/compose_files/services.docker-compose.yml up --force-recreate -d
	
stop:
	docker compose -f shared/compose_files/docker-compose.yml down --remove-orphans
	docker compose -f shared/compose_files/services.docker-compose.yml down --remove-orphans

stop-v:
	docker compose -f shared/compose_files/docker-compose.yml down --remove-orphans -v
	docker compose -f shared/compose_files/services.docker-compose.yml down --remove-orphans -v

glitchtip-migrate:
	docker exec  cartord-gweb ./manage.py migrate

glitchtip-superuser:
	docker exec -it  cartord-gweb ./manage.py createsuperuser

ps-ch:
	Get-ChildItem -Path . -Recurse -Include '__pycache__', '*.pyc' | Remove-Item -Recurse -Force

wsl-ch:
	sudo find . -type d -name "__pycache__" -exec rm -rf {} +

truncate:
	docker exec -it cartord-pg psql -U rayco -d auth_db -c "TRUNCATE buyer;"
	docker exec -it cartord-pg psql -U rayco -d auth_db -c "TRUNCATE seller;"
# 	docker exec -it cartord-pg psql -U rayco -d inventory_db -c "TRUNCATE inventory;"



git:
	git add .
	git commit -m "$(filter-out $@,$(MAKECMDGOALS))"
	git push
%:
	@:
