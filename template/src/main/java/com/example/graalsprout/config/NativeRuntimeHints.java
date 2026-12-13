package __PACKAGE__.config;

import __PACKAGE__.api.HelloController;
import java.util.List;
import org.springframework.aot.hint.MemberCategory;
import org.springframework.aot.hint.RuntimeHints;
import org.springframework.aot.hint.RuntimeHintsRegistrar;

/**
 * GraalVM native-image hints for the parts of this application that reflection
 * reaches at runtime and Spring AOT cannot infer on its own:
 *
 * <ul>
 *   <li>Jackson databind serializes/deserializes the types in
 *       {@code JACKSON_TYPES} — every type below gets full
 *       field/method/constructor reflection so databind behaves exactly as
 *       on the JVM.</li>
 *@@WITH_DB:START@@
 *   <li>Liquibase instantiates custom changeset classes by name from the
 *       changelog YAML; register them in {@code LIQUIBASE_CUSTOM_CHANGES}.</li>
 *@@WITH_DB:END@@
 *   <li>Classpath resources read at runtime must be registered as patterns,
 *       otherwise the closed-world native image will not bundle them.</li>
 * </ul>
 *
 * <p>Third-party libraries are covered by Spring AOT hints plus the GraalVM
 * reachability-metadata repository, which the native-maven-plugin merges in
 * via its {@code add-reachability-metadata} goal when {@code -Pnative} is
 * active. Reflection that neither covers can be captured with the GraalVM
 * tracing agent and committed under
 * {@code META-INF/native-image/__GROUP_ID__/__ARTIFACT_ID__/} — see the
 * regeneration instructions in README.md.
 *
 * <p><b>Rule:</b> when adding a Jackson-serialized type, register it in
 * {@code JACKSON_TYPES} in the same change. Primitive {@code boolean} DTO
 * <i>fields</i> must also declare a setter ({@code setX(boolean)}): on
 * GraalVM native images, Jackson's field-setter MethodHandle adaptation can
 * corrupt {@code Boolean} into {@code Integer} (oracle/graal#12596). Record
 * boolean components are unaffected (canonical-constructor access).
 */
public class NativeRuntimeHints implements RuntimeHintsRegistrar {

  private static final MemberCategory[] JACKSON_CATEGORIES = {
      MemberCategory.PUBLIC_FIELDS,
      MemberCategory.DECLARED_FIELDS,
      MemberCategory.ACCESS_PUBLIC_FIELDS,
      MemberCategory.ACCESS_DECLARED_FIELDS,
      MemberCategory.INTROSPECT_PUBLIC_CONSTRUCTORS,
      MemberCategory.INTROSPECT_DECLARED_CONSTRUCTORS,
      MemberCategory.INVOKE_PUBLIC_CONSTRUCTORS,
      MemberCategory.INVOKE_DECLARED_CONSTRUCTORS,
      MemberCategory.INTROSPECT_PUBLIC_METHODS,
      MemberCategory.INTROSPECT_DECLARED_METHODS,
      MemberCategory.INVOKE_PUBLIC_METHODS,
      MemberCategory.INVOKE_DECLARED_METHODS,
      MemberCategory.PUBLIC_CLASSES,
      MemberCategory.DECLARED_CLASSES
  };

  private static final List<Class<?>> JACKSON_TYPES = List.of(
      HelloController.HelloResponse.class
      // TODO: add every Jackson-serialized DTO/record here, e.g. MyRequest.class
  );

  /**
   * JDK types databind instantiates reflectively when materializing
   * {@code Object}/Map/List-typed values (nothing else covers these):
   * default constructors of the standard collection implementations plus
   * BigDecimal/BigInteger.
   */
  private static final List<Class<?>> JACKSON_INSTANTIATED_TYPES = List.of(
      java.util.ArrayList.class,
      java.util.LinkedList.class,
      java.util.HashMap.class,
      java.util.LinkedHashMap.class,
      java.util.TreeMap.class,
      java.util.HashSet.class,
      java.util.LinkedHashSet.class,
      java.util.TreeSet.class,
      java.math.BigDecimal.class,
      java.math.BigInteger.class
  );

  /** Jackson annotations read reflectively from DTOs at runtime. */
  private static final List<Class<?>> JACKSON_ANNOTATIONS = List.of(
      com.fasterxml.jackson.annotation.JsonIgnoreProperties.class,
      com.fasterxml.jackson.annotation.JsonInclude.class,
      com.fasterxml.jackson.annotation.JsonTypeInfo.class,
      com.fasterxml.jackson.annotation.JsonSubTypes.class,
      com.fasterxml.jackson.annotation.JsonSubTypes.Type.class
  );
@@WITH_DB:START@@
  /** Liquibase custom change classes instantiated by name from the changelog. */
  private static final List<Class<?>> LIQUIBASE_CUSTOM_CHANGES = List.of(
      // TODO: add custom change classes, e.g. MyCustomChange.class
  );

@@WITH_DB:END@@
  @Override
  public void registerHints(RuntimeHints hints, ClassLoader classLoader) {
    for (Class<?> type : JACKSON_TYPES) {
      hints.reflection().registerType(type, JACKSON_CATEGORIES);
    }
    for (Class<?> type : JACKSON_INSTANTIATED_TYPES) {
      hints.reflection().registerType(type,
          MemberCategory.INVOKE_PUBLIC_CONSTRUCTORS,
          MemberCategory.INTROSPECT_PUBLIC_CONSTRUCTORS,
          MemberCategory.INVOKE_DECLARED_CONSTRUCTORS,
          MemberCategory.INTROSPECT_DECLARED_CONSTRUCTORS);
    }
    for (Class<?> type : JACKSON_ANNOTATIONS) {
      hints.reflection().registerType(type, JACKSON_CATEGORIES);
    }
@@WITH_DB:START@@
    for (Class<?> type : LIQUIBASE_CUSTOM_CHANGES) {
      hints.reflection().registerType(type,
          MemberCategory.INVOKE_PUBLIC_CONSTRUCTORS,
          MemberCategory.INTROSPECT_PUBLIC_CONSTRUCTORS,
          MemberCategory.PUBLIC_CLASSES,
          MemberCategory.DECLARED_CLASSES);
    }
    hints.resources().registerPattern("db/changelog/db.changelog-master.yaml");
    hints.resources().registerPattern("db/migration/*.sql");
@@WITH_DB:END@@
    hints.resources().registerPattern("application.yml");
    // TODO: register other classpath resources read at runtime, e.g.
    // hints.resources().registerPattern("instruments.csv");
    // hints.resources().registerPattern("static/.*");    // embedded frontend
    // hints.resources().registerPattern("templates/.*"); // server-side templates
  }
}
