# Arquitectura de la Guardería — Petsitting by Cathy

Mapa visual del sistema. Detalle técnico: [docs/ARQUITECTURA.md](./docs/ARQUITECTURA.md).

---

## 1. Vista general

```mermaid
flowchart TB
  subgraph usuarios [Personas]
    Admin[Admin]
    Cuidador[Cuidador]
  end

  subgraph front [Frontend React PWA - Vercel]
    Dash[Tablero diario]
    Voz[Reporte por voz]
    Cal[Calendario]
    Hist[Historial animal]
    Panel[Panel Admin]
  end

  subgraph api [Backend FastAPI - Render]
    Auth[Auth JWT]
    Animals[Animals]
    Reports[Reports + NLP]
    Reservas[Reservations]
    Calendar[Calendar alerts]
    Gastos[Expenses]
    DashAPI[Dashboard clima IA]
  end

  subgraph datos [Datos]
    PG[(PostgreSQL Supabase)]
    Store[(Supabase Storage)]
    Qdrant[(Qdrant vectores)]
  end

  subgraph ia [IA]
    Groq[Groq STT / Vision]
    DeepSeek[DeepSeek NLP]
  end

  Admin --> Panel
  Admin --> Cal
  Cuidador --> Dash
  Cuidador --> Voz
  Cuidador --> Hist

  Panel --> Auth
  Dash --> Auth
  Voz --> Reports
  Cal --> Reservas
  Cal --> Calendar
  Hist --> Animals
  Panel --> Animals
  Panel --> Gastos
  Dash --> DashAPI

  Auth --> PG
  Animals --> PG
  Animals --> Store
  Reports --> PG
  Reports --> Qdrant
  Reports --> Groq
  Reports --> DeepSeek
  Reservas --> PG
  Gastos --> PG
  DashAPI --> DeepSeek
```

---

## 2. Dos mundos de mascotas

```mermaid
flowchart LR
  subgraph guarderia [Guardería externa - is_daycare true]
    G1[Casita diaria]
    G2[Tablero cuidador]
    G3[Vet / Baño en calendario]
  end

  subgraph internas [Internas - is_daycare false]
    I1[Estadías / reservas]
    I2[Ingreso y egreso]
    I3[Sin casita permanente]
  end

  Animal[(Animal)] -->|true| guarderia
  Animal -->|false| internas
```

| Admin | Flag | Uso |
|-------|------|-----|
| Mascotas / Guardería | `is_daycare = true` | Día a día en casita |
| Pacientes / Internas | `is_daycare = false` | Reservas de estadía |

---

## 3. Día a día en guardería

```mermaid
sequenceDiagram
  participant C as Cuidador
  participant App as PWA
  participant API as FastAPI
  participant IA as Groq + DeepSeek
  participant DB as PostgreSQL

  C->>App: Abre tablero
  App->>API: GET animals / reports / alerts
  API->>DB: Mascotas activas + reportes
  DB-->>App: Fichas del día

  C->>App: Graba audio del reporte
  App->>API: POST /reports/analyze-voice
  API->>IA: STT Whisper + NLP
  IA-->>API: Eventos / severidad / tags
  API-->>App: Wizard de revisión
  C->>App: Confirma o edita
  App->>API: POST /reports/confirm
  API->>DB: Guarda reporte + eventos
  Note over API,DB: Si es crítico → critical_alerts
```

---

## 4. Calendario y reservas

```mermaid
flowchart TB
  Cal[Calendario Admin]

  Cal --> Estadia[Estadía / Nueva reserva]
  Cal --> Vet[Llevar / Viene de veterinaria]
  Cal --> Bano[Llevar a bañar]

  Estadia -->|solo| Internas[is_daycare false]
  Vet -->|solo| Ext[is_daycare true]
  Bano -->|solo| Ext

  Estadia --> Estados[Pendiente → Confirmada → Ingresada → Finalizada]
```

---

## 5. Núcleo de datos de la guardería

```mermaid
erDiagram
  SPECIES ||--o{ ANIMAL : tiene
  BREED ||--o{ ANIMAL : tiene
  ANIMAL ||--o| ANIMAL_CARE_PROFILE : perfil
  ANIMAL ||--o{ RESERVATION : reservas
  ANIMAL ||--o{ REPORT : reportes
  ANIMAL ||--o{ VACCINE : vacunas
  ANIMAL ||--o{ DEWORMING : desparasitaciones
  ANIMAL ||--o{ ATTACHMENT : fotos
  USER ||--o{ REPORT : carga
  REPORT ||--o{ REPORT_EVENT : eventos
  REPORT ||--o{ CRITICAL_ALERT : alertas

  ANIMAL {
    int id
    string name
    bool is_daycare
    bool is_active
    float weight_kg
  }
  RESERVATION {
    int id
    date start
    date end
    string status
    string event_type
  }
  REPORT {
    int id
    datetime created_at
    string transcript
    string severity
  }
```

---

## 6. Panel admin — mapa de secciones

```mermaid
flowchart TB
  Admin["Panel admin"]

  Admin --> Mascotas["Mascotas guardería"]
  Admin --> Internas["Internas y pacientes"]
  Admin --> Reporte["Generación reporte"]
  Admin --> IA["Consumo IA"]
  Admin --> Gastos["Gastos"]
  Admin --> Catalogos["Catálogos"]
  Admin --> Export["Exportar historias"]
  Admin --> Auditoria["Auditoría y gráficos"]
  Admin --> Users["Usuarios"]
  Admin --> Diccionario["Diccionario, colores y análisis"]

  Mascotas --> Ficha["Ficha, libreta, meds y obs"]
  Internas --> Ficha
  Auditoria --> Charts["Periodo 1 a 24 meses"]
  Gastos --> Rubros["Vet, desparasitación, guardería y servicios"]
```

---

## 7. Stack de despliegue

```mermaid
flowchart LR
  User[Usuario móvil / desktop]
  User --> Vercel[Vercel - Frontend]
  Vercel -->|/api rewrite| Render[Render - FastAPI]
  Render --> SupaDB[(Supabase Postgres)]
  Render --> SupaStore[(Supabase Storage)]
  Render --> QdrantCloud[Qdrant Cloud]
  Render --> GroqAPI[Groq]
  Render --> DeepSeekAPI[DeepSeek]
```

---

## Lectura rápida

| Pregunta | Dónde |
|----------|--------|
| ¿Quién usa qué? | Diagrama 1 + roles en [docs/README.md](./docs/README.md) |
| ¿Guardería vs internas? | Diagrama 2 |
| ¿Cómo entra un reporte? | Diagrama 3 · [README_NLP.md](./README_NLP.md) |
| ¿Calendario? | Diagrama 4 |
| ¿Tablas? | Diagrama 5 · [README_BDD.md](./README_BDD.md) |
| ¿Gráficos de auditoría? | [README_GRAFICOS.md](./README_GRAFICOS.md) |
