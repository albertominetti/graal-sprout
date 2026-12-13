package __PACKAGE__;

import __PACKAGE__.config.NativeRuntimeHints;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.ImportRuntimeHints;

@SpringBootApplication
@ImportRuntimeHints(NativeRuntimeHints.class)
public class __CLASS_PREFIX__Application {

  public static void main(String[] args) {
    SpringApplication.run(__CLASS_PREFIX__Application.class, args);
  }
}
