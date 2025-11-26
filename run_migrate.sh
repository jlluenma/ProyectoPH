#!/bin/sh
python manage.py migrate
```

#### Paso 2: Ejecutar el Script a Través del CLI (Método Seguro)

Ahora, en lugar de pasar la ruta larga, le decimos a `railway run` que ejecute el comando `python manage.py migrate` directamente en la terminal remota:

**Ejecuta estos comandos en tu terminal local (CMD/PowerShell):**

1.  **Ejecutar Migraciones:**
    ```bash
    railway run python manage.py migrate
    ```

2.  **Crear Superusuario:**
    ```bash
    railway run python manage.py createsuperuser