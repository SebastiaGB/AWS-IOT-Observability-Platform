# Bootstrap

Este root module define el código para un bucket S3 dedicado al estado Terraform. Bootstrap utiliza estado local de forma permanente, también después de crear el bucket: su estado no se guardará en el bucket que administra, para evitar una dependencia circular.

La configuración base está en `versions.tf` y `providers.tf`: requiere Terraform 1.10 o superior y configura el provider AWS en `eu-west-1`. La restricción del provider es `>= 5.0, < 7.0`.

El root module se inicializó localmente con `terraform init -backend=false`; su `.terraform.lock.hcl` independiente fija `hashicorp/aws` en `6.75.0`. `terraform fmt -check` y `terraform validate` pasaron. No se configuró backend remoto ni se conectó con AWS.

## Diseño del bucket de estado

Se creará un único bucket S3 dedicado al estado Terraform en `eu-west-1`. El nombre seguirá la convención `iot-observability-platform-tfstate-<account-id>`; el identificador real de cuenta se obtendrá en una fase futura y el nombre definitivo deberá ser globalmente único.

Controles previstos:

- S3 Block Public Access activado en sus cuatro opciones.
- Object Ownership `BucketOwnerEnforced`, con ACL deshabilitadas.
- Versionado habilitado.
- Cifrado predeterminado SSE-S3 (`AES256`), sin claves KMS administradas por el cliente.
- Sin hosting web, acceso público ni reglas de ciclo de vida que expiren versiones del estado o archivos de bloqueo.
- Sin buckets adicionales para este propósito.

El bucket no se duplicará en `modules/storage/`.

## Código definido en esta fase

Los archivos `s3.tf`, `variables.tf`, `locals.tf` y `outputs.tf` definen:

- Un `aws_s3_bucket` con `force_destroy = false`, protección `prevent_destroy = true` y etiquetas del proyecto.
- S3 Block Public Access con sus cuatro opciones activadas.
- Object Ownership `BucketOwnerEnforced`.
- Versionado habilitado.
- Cifrado predeterminado SSE-S3 (`AES256`).
- Política que deniega todas las operaciones S3 cuando `aws:SecureTransport` es `false`, aplicada al ARN del bucket y a sus objetos.
- La variable obligatoria `aws_account_id`, validada como exactamente 12 dígitos, utilizada para formar el nombre según la convención aprobada.
- Outputs para nombre, ARN y región del bucket, además de la clave prevista de DEV.

No se añaden reglas de ciclo de vida S3, Object Lock, KMS ni recursos adicionales.

## Acceso futuro y flujo de creación

Las políticas IAM futuras limitarán el acceso a identidades autorizadas. El listado se acotará al bucket y, cuando sea viable, al prefijo de DEV. La lectura/escritura del estado se limitará a `environments/dev/terraform.tfstate`. Terraform necesitará consultar, crear, leer y eliminar el archivo de bloqueo S3 `.tflock`. Se denegará el acceso público y se requerirá TLS.

Los roles de ejecución local y OIDC de GitHub Actions se definirán por separado en fases futuras. El usuario informa que el perfil SSO local `portfolio` funciona; no se ha utilizado ni verificado desde esta sesión. No se incluyen credenciales en el repositorio.

El usuario informa que el bucket `iot-observability-platform-tfstate-795776474230` se creó en su cuenta. Codex no ha consultado AWS ni verificado su existencia o controles. El ID usado en el código fue proporcionado en las instrucciones de la fase 05.6.

Procedimiento futuro, aún no ejecutado:

1. Configurar acceso local autorizado a la cuenta personal AWS.
2. Inicializar y aplicar este root module con estado local para crear el bucket y sus controles.
3. Verificar la identidad de cuenta y el nombre real del bucket.
4. Mantener configurado en `environments/dev/` el backend S3 con clave `environments/dev/terraform.tfstate`, región `eu-west-1`, `encrypt = true` y `use_lockfile = true`.
5. Tras comprobar la identidad y el bucket, ejecutar `terraform init -migrate-state` desde `environments/dev/` para migrar su estado local.
6. Verificar lectura del estado remoto y funcionamiento del bloqueo antes de continuar.
7. Mantener local el estado de este bootstrap; no migrarlo al bucket que administra.

No borrar manualmente archivos de estado local ni el bucket. La migración y cualquier limpieza posterior requieren verificación explícita.

El estado de bootstrap sigue siendo local. El backend S3 está configurado en el código de DEV, pero su migración aún no se ha ejecutado; los archivos de estado locales deben conservarse hasta verificar la migración. No se han realizado llamadas a AWS desde esta fase.
