package __PACKAGE__;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.core.env.Environment;
import org.springframework.test.web.servlet.MockMvc;

@SpringBootTest
@AutoConfigureMockMvc
class __CLASS_PREFIX__ApplicationTest {

  @Autowired MockMvc mvc;
  @Autowired Environment environment;

  @Test
  void helloEndpointSerializesRecord() throws Exception {
    mvc.perform(get("/api/hello"))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.message").value("Hello from __ARTIFACT_ID__"))
        .andExpect(jsonPath("$.nativeReady").value(true));
  }

  @Test
  void lowRamThreadingConstraintsAreBound() {
    // Virtual threads replace the platform-thread pool; with them enabled
    // server.tomcat.threads.max is inert, so max-connections is the cap.
    assertThat(environment.getProperty("spring.threads.virtual.enabled", Boolean.class))
        .isTrue();
    assertThat(environment.getProperty("server.tomcat.max-connections", Integer.class))
        .isEqualTo(__MAX_CONNECTIONS__);
  }
}
