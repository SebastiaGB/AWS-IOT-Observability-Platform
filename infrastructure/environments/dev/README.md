# Entorno DEV

`main.tf` conecta los ocho módulos de `infrastructure/modules/`. El root module mantiene `backend.tf` con S3 remoto, cifrado y lockfile nativo. El backend está configurado, pero el estado local no se ha migrado y debe conservarse.

## Arquitectura definida

- VPC `10.0.0.0/16`, dos AZ, seis subredes públicas/aplicación/datos, IGW, NAT único y endpoints ECR API/Docker, CloudWatch Logs, Secrets Manager y S3.
- Seis Security Groups propios: ALB, backend, simulador, Grafana, RDS y VPC Endpoints. CloudFront crea automáticamente su séptimo SG de servicio al crear el VPC Origin; no lo administra Terraform. Las reglas del ALB permiten el prefijo administrado por CloudFront.
- Un ALB interno compartido: Beanstalk con una instancia en un entorno Load Balanced, y Grafana Fargate como segundo target group. CloudFront VPC Origin llega al ALB.
- CloudFront con OAC y S3 privado para frontend, `/api/*` al ALB y `/grafana*` al ALB. Se usa el hostname predeterminado de CloudFront.
- Dos repositorios ECR (backend y simulador), ECS Fargate con una tarea para simulador y otra para Grafana.
- RDS PostgreSQL 16, `db.t4g.micro`, 20 GB gp3, Single-AZ, siete días de backups y cifrado con clave administrada por Secrets Manager.
- Cognito User Pool, cliente web, grupos `admin`/`viewer` y dominio gestionado.
- Tres log groups con siete días, seis alarmas, dashboard y topic SNS/email configurable.
- AWS Budget mensual configurable (referencia inicial 20 USD, alertas 50/80/100 %).

## Valores de configuración

Se pueden pasar por `-var` o mediante un `terraform.tfvars` local que no se versiona. Antes de un futuro plan/apply habrá que establecer al menos:

- `beanstalk_solution_stack`: nombre/ARN exacto de la plataforma Python 3.12 de Elastic Beanstalk en `eu-west-1`.
- `simulator_image_tag`: tag inmutable publicado en el ECR del simulador.
- `grafana_root_url`: URL externa exacta `https://<dominio-cloudfront>/grafana/`; la distribución debe conocerse para configurar este valor en el despliegue.
- `frontend_bucket_name`: confirmar que el nombre predeterminado sigue disponible globalmente.
- `notification_email`: opcional; al usarlo, hay que confirmar la suscripción SNS por email.
- `monthly_budget_amount` y `alarm_thresholds`: revisar según costes y métricas reales.

La identidad/ID de cuenta por defecto es `795776474230`, indicado para la cuenta personal del proyecto. No se configuran credenciales AWS en Terraform.

## Secretos y preparación de aplicaciones

RDS crea su secreto maestro gestionado por AWS y un secreto vacío separado para credenciales de aplicación. No se pasa el secreto maestro a las tareas. Grafana tiene un secreto vacío para la contraseña de administrador. Ambos secretos vacíos deben poblarse de forma segura fuera de Terraform antes de iniciar las aplicaciones. El schema/formato de los secretos, usuarios PostgreSQL de mínimo privilegio, base de datos propia de Grafana, datasource, OAuth de Grafana y cliente OAuth/callbacks de Cognito requieren coordinación con la configuración de aplicaciones. Esta fase no modifica backend, simulador ni Grafana.

La infraestructura crea los repositorios ECR pero no publica imágenes. La etiqueta de imagen del simulador debe existir antes de iniciar ECS. Elastic Beanstalk aún necesita recibir una versión/artefacto de backend mediante el flujo de aplicación que se defina; no se cambia código de backend en esta fase.

Los seis umbrales de CloudWatch son propuestas configurables: CPU del simulador/Grafana/RDS 80 %, espacio libre RDS 2 GiB, ALB 5 errores 5xx y latencia 2 s. La documentación existente define umbrales de sensores de la sala, no umbrales AWS, así que estos defaults deben revisarse antes del despliegue. Grafana y CloudWatch monitorizan indicadores diferentes.

## Coste

El presupuesto por defecto de 20 USD es una referencia del diseño y no un límite de gasto. La estimación orientativa previa para la arquitectura encendida 24/7 era aproximadamente 155–170 USD/mes; hace falta calcular precios actualizados antes de desplegar. NAT Gateway, ALB, RDS, Beanstalk, tareas ECS y CloudFront pueden generar costes continuos.

## Validación y backend

No se ejecutó `plan`, `apply`, AWS CLI ni se contactó con AWS. No se migró el estado. Los pasos de inicialización remota y despliegue no se ejecutan en esta fase. Los archivos locales `terraform.tfstate` y `terraform.tfstate.backup` deben permanecer intactos.
