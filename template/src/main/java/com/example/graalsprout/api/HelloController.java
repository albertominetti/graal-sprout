package __PACKAGE__.api;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Minimal endpoint proving the whole native-image reflection path: the nested
 * record is serialized by Jackson at runtime, so it must stay registered in
 * {@code config.NativeRuntimeHints} (record components are unaffected by the
 * GraalVM primitive-boolean field-setter bug — see the hints javadoc).
 */
@RestController
public class HelloController {

  public record HelloResponse(String message, boolean nativeReady) {}

  @GetMapping("/api/hello")
  HelloResponse hello() {
    return new HelloResponse("Hello from __ARTIFACT_ID__", true);
  }
}
