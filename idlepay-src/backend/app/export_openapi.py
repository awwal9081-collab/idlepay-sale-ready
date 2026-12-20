import json
from pathlib import Path
from app.main import app

def main():
    output = Path("openapi.json")
    output.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI specification to {output.resolve()}")

if __name__ == "__main__":
    main()
