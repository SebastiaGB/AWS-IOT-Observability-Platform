# Almacenamiento y distribución

Define el bucket privado del frontend, OAC, distribución CloudFront y dos repositorios ECR (backend y simulador). CloudFront usa el ALB interno como VPC Origin para `/api/*` y `/grafana*`; la entrada pública usa el dominio predeterminado de CloudFront.
