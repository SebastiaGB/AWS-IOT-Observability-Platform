# Cómputo

Define un único ALB interno para Beanstalk y Grafana, Beanstalk de instancia única, un clúster ECS con una tarea Fargate para simulador y otra para Grafana, roles IAM y logs. Beanstalk administra su target group y regla `/api/*`; Terraform crea el target group y regla `/grafana*`. El secreto vacío para la contraseña de Grafana debe recibir un valor fuera de banda antes de arrancar la tarea.
