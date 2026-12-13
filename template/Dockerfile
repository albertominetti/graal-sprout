# syntax=docker/dockerfile:1
# JVM production image (rollback path): Maven (Java __JAVA_VERSION__) builds the
# Spring Boot backend, JRE __JAVA_VERSION__ runs the fat jar.
# Production normally deploys the GraalVM native variant (Dockerfile.native);
# point the platform back to this file to roll back to the JVM.
#   docker build -t __ARTIFACT_ID__ .
#   docker run --rm -p __PORT__:__PORT__ -e PORT=__PORT__ __ARTIFACT_ID__

FROM docker.io/library/eclipse-temurin:__JAVA_VERSION__-jdk-alpine AS backend
WORKDIR /app/backend
COPY pom.xml mvnw ./
COPY .mvn ./.mvn
RUN chmod +x mvnw && ./mvnw -B -q dependency:go-offline || true
COPY src ./src
RUN ./mvnw -B package -DskipTests

FROM docker.io/library/eclipse-temurin:__JAVA_VERSION__-jre-alpine
WORKDIR /app
RUN addgroup -S app && adduser -S app -G app
COPY --from=backend /app/backend/target/__ARTIFACT_ID__-1.0.0.jar /app/app.jar
USER app
EXPOSE __PORT__
# Low-RAM ergonomics for the rollback JVM: cap the heap at 50% of the
# container memory limit, leaving the rest for metaspace, thread stacks and
# native buffers, and use the low-footprint Serial GC. Request handling runs
# on virtual threads (spring.threads.virtual.enabled), so there is no large
# platform-thread pool to size a stack for here. Set a container memory
# limit for MaxRAMPercentage to key off.
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=50.0", "-XX:+UseSerialGC", "-jar", "/app/app.jar"]
