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
| Builder args | `-J-Xmx5g`, `--parallelism=2`, `-H:+StaticExecutableWithDynamicLibC`, `-H:EnableURLProtocols=http,https` | bounds builder heap while fitting PostgreSQL/Liquibase analysis; runs on slim Debian |
| Threads | virtual threads with profile-specific Tomcat and Hikari limits | bounds open sockets and database connections independently |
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
./scripts/new-project.sh --name shop-api --group-id com.acme.shop --with-db --memory-profile micro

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

## Memory profiles and native benchmarks

`--memory-profile` selects defaults at generation time. All profiles use
virtual threads and expose only health over HTTP through Actuator. `micro`
also disables access to all other Actuator endpoints.

| Profile | Native heap | Tomcat connections | Hikari pool with `--with-db` |
|---|---:|---:|---:|
| micro | 96 MiB | 64 | 3 |
| balanced (default) | 128 MiB | 256 | 5 |
| performance | 512 MiB | 1024 | 15 |

Heap limits exclude native buffers, stacks and code. Socket limits do not
cap concurrent requests. Hikari keeps zero minimum idle connections.

Repository CI builds `balanced` without a database and `micro` with PostgreSQL.
Generated native workflows run the same benchmark before publishing or
completing the smoke test. The Actions summary reports Docker start to
health, idle RSS after two seconds, peak RSS sampled every 50 ms during
load, binary and local image sizes, p95 and throughput for `/api/hello`
(eight clients, ten seconds). Compare runs of the same profile and workload.
Changes worse than 20% against the previous available Actions cache warn.
`micro` also warns above 80 MiB idle, 150 MiB under load, 1 s to health or
150 MiB image size. These are targets, not measured guarantees.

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
