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
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
