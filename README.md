# graal-sprout

A scaffolding seed for **Java 25 + Spring Boot** projects that build both a JVM
fat jar and a **GraalVM native executable** — for any new service where you
want the GraalVM setup without re-deriving it.

Distilled from three production services that each solved the same problem
(Spring AOT hints, Jackson/Liquibase reflection gaps, resource registration,
Docker/CI/Render wiring) in three slightly different ways. `graal-sprout`
keeps the common 90% and resolves the divergences one way, on purpose:

| Decision | graal-sprout choice | Why |
|---|---|---|
| Native invocation | flat `native-maven-plugin` + `./mvnw -Pnative native:compile` | the style proven in two production Docker/CI paths; plain `mvn package` stays a JVM jar |
| Hints | one central `NativeRuntimeHints` registrar for reflection **and** resources | single source of truth, reviewable in one file |
| Builder args | `-J-Xmx3g` (builder heap) + `-R:MaxHeapSize=128m` (runtime heap cap), `-H:+StaticExecutableWithDynamicLibC`, `-H:EnableURLProtocols=http,https` | bounded build-time and runtime RAM; runs on a bare slim-Debian image (glibc + zlib only), no sidecar `.so` files |
| Threads | `spring.threads.virtual.enabled=true`, `server.tomcat.max-connections=256`, Hikari pool 5 / idle 0 (with `--with-db`) | virtual threads need no platform pool; `threads.max` is inert once they are on, so connections are capped instead |
| Docker | multi-stage build inside `Dockerfile.native` (default) or CI-built binary → GHCR (variant) | build what you deploy; the GHCR variant fits registry-pull deploys |
| Native CI | Docker build + smoke test of the exact deployed image | catches native-only hint regressions the JVM suite cannot see |
| Maven | wrapper (`mvnw`) always | no system-Maven or curl-a-tarball hacks in Dockerfiles |

## Generate a project

```bash
git clone https://github.com/albertominetti/graal-sprout.git
cd graal-sprout

# minimal native-ready service (JVM tests + Render docker blueprint + native smoke CI)
./scripts/new-project.sh --name shop-api --group-id com.acme.shop --port 8080

# with PostgreSQL + Liquibase
./scripts/new-project.sh --name shop-api --group-id com.acme.shop --with-db

# CI compiles natively and pushes ghcr.io/<owner>/shop-api:native; Render pulls it
./scripts/new-project.sh --name shop-api --group-id com.acme.shop \
  --native-ci ghcr --render image --github-owner albertominetti
```

Run `./scripts/new-project.sh --help` for every flag (Spring Boot / Java /
GraalVM versions, Render region and service name, output directory).
The generator substitutes tokens in `template/`, applies the `--with-db` /
`--render` conditional blocks, renames the dummy Java package and the
`META-INF/native-image/<groupId>/<artifactId>/` directory, and fails if any
token survives. You can also use this repository's GitHub **"Use this
template"** button and run the script from the copy.

What you get: a runnable Spring Boot web service (`GET /api/hello` returning
a Jackson record — deliberately on the native reflection path), actuator
health at `/actuator/health`, graceful shutdown, `.env` import, JVM +
native Dockerfiles, CI, an optional Render blueprint, and a README with the
native-image maintainer checklist (registering Jackson types, the
primitive-boolean setter bug oracle/graal#12596, build-time
`@ConditionalOnProperty`, tracing-agent metadata regeneration).

## Template layout

```
scripts/new-project.py      generator (new-project.sh is a thin wrapper)
template/
  pom.xml                   Boot parent + native-maven-plugin (versions inherited)
  Dockerfile                JVM rollback image
  Dockerfile.native         GraalVM multi-stage build (default)
  Dockerfile.native.ghcr    runtime-only variant for the GHCR workflow
  render.docker.yaml        Render builds Dockerfile.native
  render.image.yaml         Render pulls ghcr.io/<owner>/<artifact>:native
  .github/workflows/
    ci.yml                  JVM build + tests
    native.yml              Docker native build + smoke test
    native-image.ghcr.yml   setup-graalvm → native:compile → GHCR push
  src/main/java/com/example/graalsprout/   (renamed to your package)
    __CLASS_PREFIX__Application.java
    api/HelloController.java
    config/NativeRuntimeHints.java
  src/main/resources/
    application.yml
    META-INF/native-image/com.example/graal-sprout-app/
      resource-config.json  (start empty; hints registrar is the source of truth)
    db/changelog/           (only with --with-db; one sample changeset)
  src/test/java/...         application test + deployment BlueprintTest
```

## Keeping generated projects current

Versions are pinned where they belong: Spring Boot via the parent POM
(`--spring-boot-version`, default 4.2.0), GraalVM/Java via the
`__GRAALVM_TAG__`/`__JAVA_VERSION__` tokens (default 25, floating `:25` image
tags like the projects this was distilled from). Re-run the generator for a
new project when defaults move; generated projects are independent copies —
bump versions by editing their `pom.xml`/`Dockerfile.native` directly.

## Deliberately out of scope (v1)

- **Frontends**: embed a built SPA as classpath `static/**` resources and
  register the pattern in `NativeRuntimeHints`, or copy a `dist/` directory
  next to the binary in `Dockerfile.native` — both patterns are noted in the
  generated hints/README. Frontend toolchains (Node stages, frontend-maven-plugin)
  are project-specific; add them per project.
- **Custom tracing-agent `reflect-config.json`**: generated per project when
  needed (procedure in the generated README), never templated.
- **Non-web Spring Boot apps**: the template is a webmvc service (`PORT`,
  actuator health). The native setup (pom, hints, Dockerfiles, CI) carries
  over unchanged.

## License

MIT — see [LICENSE](LICENSE).
