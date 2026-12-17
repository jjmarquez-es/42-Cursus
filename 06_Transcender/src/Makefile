
GREEN		= \033[0;32m
YELLOW		= \033[0;33m
RED			= \033[0;31m
RESET		= \033[0m

COMPOSE		= docker compose

CERTS_DIR	= deployment/certs
CERT_KEY	= $(CERTS_DIR)/IO_moon.key
CERT_CRT	= $(CERTS_DIR)/IO_moon.crt
STORAGE_DIR = ../doc_storage
BACKUP_DIR	= ../backups

TAILWIND_SCRIPT	= deployment/tailwind/build.sh
TAILWIND_CSS	= frontend/css/tailwind.css

INIT_VAULT_SCRIPT =	deployment/scripts/init_vault.sh
SEED_DATAS_SCRIPT = deployment/scripts/seed_datas.sh


all: certs tailwind up

# Generate SSL certificates automatically if they do not exist
certs:
	@set -e; \
	if [ ! -f $(CERT_CRT) ] || [ ! -f $(CERT_KEY) ]; then \
		echo "$(YELLOW)Generando certificados SSL autofirmados para Nginx...$(RESET)"; \
		mkdir -p $(CERTS_DIR); \
		openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
			-keyout $(CERT_KEY) -out $(CERT_CRT) \
			-subj "/C=ES/ST=Andalucia/L=Malaga/O=42/OU=Students/CN=localhost"; \
		echo "$(GREEN)Certificados generados correctamente en $(CERTS_DIR).$(RESET)"; \
	else \
		echo "$(GREEN)Los certificados SSL ya existen.$(RESET)"; \
	fi

# Compile Tailwind CSS for production and copy it to frontend/css/
tailwind:
	@echo "$(YELLOW)Compilando Tailwind CSS...$(RESET)"
	@bash $(TAILWIND_SCRIPT)

# Raise the project respecting the Vault initialization order
up: certs tailwind
	@echo "$(YELLOW)Construyendo las imágenes...$(RESET)"
	$(COMPOSE) build

	@echo "$(YELLOW)Arrancando PostgreSQL y Vault...$(RESET)"
	$(COMPOSE) up -d db vault

	@echo "$(YELLOW)Inicializando los secretos de Vault...$(RESET)"
	bash $(INIT_VAULT_SCRIPT)

	@echo "$(YELLOW)Arrancando los servicios...$(RESET)"
	$(COMPOSE) up -d

	@echo "$(GREEN)Proyecto levantado. Backend en https://localhost/api/ | Frontend en https://localhost/$(RESET)"


# Download containers (without deleting data volumes)
down:
	@echo "$(YELLOW)Deteniendo y eliminando contenedores...$(RESET)"
	$(COMPOSE) down


# Stop containers without deleting them
stop:
	@echo "$(YELLOW)Pausando contenedores...$(RESET)"
	$(COMPOSE) stop

# Start previously paused containers
start:
	@echo "$(YELLOW)Arrancando contenedores...$(RESET)"
	$(COMPOSE) start


# View the logs of all containers in real time
logs:
	$(COMPOSE) logs -f

# Incorporate demo data only when requested.
seed:
	@echo "$(YELLOW)Inicializando el sembrado de datos...$(RESET)"
	bash "$(SEED_DATAS_SCRIPT)"


# Basic cleaning: Download containers and delete volumes (database)
clean:
	@echo "$(RED)Limpiando contenedores y volúmenes de datos...$(RESET)"
	$(COMPOSE) down -v --remove-orphans

# Full Cleanup: Delete containers, volumes, created images, certificates, and physical files
fclean: clean
	@echo "$(RED)Limpieza profunda: borrando imágenes, certificados, CSS compilado y datos de almacenamiento...$(RESET)"
	$(COMPOSE) down -v --rmi all --remove-orphans
	rm -rf $(CERTS_DIR)
	rm -f $(TAILWIND_CSS)
	sudo rm -rf $(STORAGE_DIR)
	sudo rm -rf $(BACKUP_DIR)
	@echo "$(GREEN)Entorno completamente limpio.$(RESET)"

# Restart the project from scratch
re: fclean all

.PHONY: all certs tailwind up seed down stop start logs clean fclean re
