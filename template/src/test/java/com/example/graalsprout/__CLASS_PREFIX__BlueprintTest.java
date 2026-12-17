package __PACKAGE__;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;

/**
 * Deployment invariants: the native and JVM Dockerfiles and the Render
 * blueprint must stay wired to GraalVM / the native build. Paths are relative
 * to the project root (the Maven working directory).
 */
class __CLASS_PREFIX__BlueprintTest {

  @Test
  void nativeDockerfileBuildsGraalVmExecutable() throws Exception {
    String dockerfile = Files.readString(Path.of("Dockerfile.native"));
@@WITH_NATIVE_DOCKER:START@@
    assertTrue(dockerfile.contains("ghcr.io/graalvm/native-image-community:__GRAALVM_TAG__"), dockerfile);
    assertTrue(dockerfile.contains("-Pnative native:compile"), dockerfile);
@@WITH_NATIVE_DOCKER:END@@
@@WITH_NATIVE_GHCR:START@@
    // GHCR variant: runtime-only image; the binary is compiled in CI
    // (.github/workflows/native-image.yml) and copied into the context.
    assertTrue(dockerfile.contains("ENTRYPOINT [\"/app/__ARTIFACT_ID__\"]"), dockerfile);
@@WITH_NATIVE_GHCR:END@@
    assertTrue(dockerfile.contains("__ARTIFACT_ID__"), dockerfile);
  }

  @Test
  void jvmDockerfileRemainsAsRollback() throws Exception {
    String dockerfile = Files.readString(Path.of("Dockerfile"));
    assertTrue(dockerfile.contains("eclipse-temurin:__JAVA_VERSION__-jdk"), dockerfile);
    assertTrue(dockerfile.contains("__ARTIFACT_ID__-1.0.0.jar"), dockerfile);
    assertTrue(dockerfile.contains("-XX:MaxRAMPercentage=50.0"), dockerfile);
    assertTrue(dockerfile.contains("-XX:+UseSerialGC"), dockerfile);
  }

  @Test
  void nativeBuildAndRuntimeHeapStayCapped() throws Exception {
    String pom = Files.readString(Path.of("pom.xml"));
    // Builder heap (build-time RAM) and the executable's default runtime heap.
    assertTrue(pom.contains("-J-Xmx3g"), pom);
    assertTrue(pom.contains("-R:MaxHeapSize=__HEAP_MB__m"), pom);
@@WITH_NATIVE_DOCKER:START@@
    String dockerfile = Files.readString(Path.of("Dockerfile.native"));
    assertTrue(dockerfile.contains("MAVEN_OPTS=\"-Xmx512m\""), dockerfile);
@@WITH_NATIVE_DOCKER:END@@
  }
@@WITH_RENDER:START@@
  @Test
  void renderBlueprintDeploysNativeVariant() throws Exception {
    String render = Files.readString(Path.of("render.yaml"));
    assertTrue(
        render.contains("dockerfilePath: ./Dockerfile.native")
            || render.contains("ghcr.io/__GITHUB_OWNER__/__ARTIFACT_ID__:native"),
        render);
  }
@@WITH_RENDER:END@@
}
