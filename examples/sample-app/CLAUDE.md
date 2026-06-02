# Sample App

```yaml
# factory-config
backend:  { paths: [src/api/**], lang: dotnet, test: "echo backend-test", build: "echo backend-build" }
frontend: { paths: [web/**], framework: react, test: "echo frontend-test", build: "echo frontend-build" }
test:     { paths: ["tests/**", "**/*.test.*"] }
```
