# Infraestructura AWS con Terraform

La implementación de DEV se compone desde `environments/dev/` y usa estos ocho módulos:

| Módulo | Responsabilidad |
| --- | --- |
| `networking` | VPC, seis subredes, IGW, NAT, rutas y VPC Endpoints |
| `security` | Security Groups de ALB, backend, simulador, Grafana y RDS; Networking añade el SG de endpoints |
| `storage` | S3 privado/OAC, CloudFront VPC Origin y repositorios ECR |
| `compute` | ALB compartido, Elastic Beanstalk, ECS Fargate, roles y logs |
| `database` | RDS PostgreSQL y secretos de base de datos |
| `cognito` | User Pool, cliente web, grupos y dominio gestionado |
| `monitoring` | Alarmas, SNS, dashboard y política SNS de Grafana |
| `cost-management` | AWS Budget y notificaciones configurables |

Las dependencias siguen las referencias de outputs: Networking → Security/Database/Compute; Cognito y Database → Compute; Compute → Storage/Monitoring; Cost Management es independiente. El módulo Networking crea el SG de los VPC Endpoints para evitar una dependencia circular entre Networking y Security. CloudFront añade automáticamente su SG administrado por el servicio al crear su VPC Origin: seis SG propios más ese SG administrado.

El backend de estado S3 solo está definido en `environments/dev/backend.tf`; `bootstrap/` conserva estado local. No se debe ejecutar `terraform init -migrate-state` hasta completar la verificación manual de cuenta y bucket y aprobar la migración.

Consulta [la guía de DEV](environments/dev/README.md) para valores obligatorios, integración pendiente de secretos/aplicaciones, alarmas propuestas y costes. Los recursos descritos aquí son código Terraform validado localmente; no se ha generado un plan ni se ha probado ningún recurso en AWS.
