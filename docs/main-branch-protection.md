# Protección gratuita de main en PRI

## Qué queda protegido

Este repositorio es privado y el plan actual no está aplicando Rulesets. Por eso, estas medidas son **salvaguardas operativas**, no una protección obligatoria del servidor GitHub.

1. `.githooks/pre-push` rechaza un push local cuyo destino sea `main`.
2. `.github/workflows/pri-branch-guard.yml` ejecuta un check en cada Pull Request hacia `main`, sin filtros de rutas que puedan dejar el check omitido.
3. El workflow observa también los pushes a `main`, pero no puede bloquearlos retroactivamente.

## Activación en cada clon local

Desde la raíz del repositorio, ejecutar una sola vez:

```bash
git config core.hooksPath .githooks
```

Comprobar que quedó configurado:

```bash
git config --get core.hooksPath
```

Debe mostrar `.githooks`. El hook se versiona en el repositorio, pero Git no activa hooks automáticamente al clonar.

## Flujo obligatorio de trabajo recomendado

```bash
git switch -c tipo/descripcion-corta
# realizar cambios y pruebas
git add .
git commit -m "tipo: descripcion"
git push -u origin tipo/descripcion-corta
```

Después abrir un Pull Request hacia `main`, esperar los checks y revisar el diff antes de fusionar.

## Límites importantes

- Un usuario puede omitir un hook local con opciones de Git, cambiar su configuración o usar otra máquina sin instalarlo.
- Un administrador con permisos de escritura puede hacer push directo desde GitHub o desde otro cliente.
- El check `PRI Branch Guard` solo se vuelve un bloqueo obligatorio cuando GitHub permite configurar una regla de protección que lo requiera. El workflow por sí solo no impone esa regla.
- No se habilitó GitHub Team, no se cambió la visibilidad del repositorio y no se modificó Supabase ni ningún despliegue.

**Estado:** protección gratuita de tipo *best effort* preparada; protección obligatoria del lado del servidor pendiente de disponibilidad del plan.
