
## Database Entity Relationship Diagram (ERD)

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFF0F6", "primaryTextColor": "#4A3040", "primaryBorderColor": "#E8A5BE", "lineColor": "#D88EAB", "background": "#FFFFFF", "mainBkg": "#FFF0F6", "textColor": "#4A3040"}}}%%
erDiagram
    direction TB

    User ||--o{ Friendship : "user_1"
    User ||--o{ Friendship : "user_2"
    User ||--o{ FriendRequest : "sender"
    User ||--o{ FriendRequest : "receiver"
    User |o--o{ MatchPlayer : "participates"
    Match ||--o{ MatchPlayer : "has"
    User ||--o{ TournamentParticipant : "registers"
    Tournament ||--o{ TournamentParticipant : "has"
    Tournament |o--o{ Match : "contains"
    Match o|--o{ Match : "advances to"
    User |o--o{ Tournament : "wins"

    User {
        uuid id PK
        varchar username UK
        varchar first_name
        varchar last_name
        varchar display_name UK
        varchar email UK
        varchar password
        varchar photo
        timestamptz created_at
        timestamptz updated_at
    }

    Friendship {
        uuid id PK
        uuid user_1_id FK
        uuid user_2_id FK
        timestamptz created_at
    }

    FriendRequest {
        uuid id PK
        uuid sender_id FK
        uuid receiver_id FK
        timestamptz created_at
    }

    Match {
        uuid id PK
        varchar game_mode
        varchar status
        timestamptz started_at
        timestamptz finished_at
        uuid tournament_id FK "nullable"
        int round_number "nullable"
        uuid next_match_id FK "nullable"
    }

    MatchPlayer {
        uuid id PK
        uuid match_id FK
        uuid user_id FK "nullable for AI"
        int score
        boolean is_winner
    }

    Tournament {
        uuid id PK
        varchar name
        varchar state
        int number_of_players
        uuid winner_user_id FK "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    TournamentParticipant {
        uuid id PK
        uuid tournament_id FK
        uuid user_id FK
        timestamptz registered_at
    }
```

### Database Tables

| Table | Description |
|---|---|
| `User` | Stores user accounts, authentication, and profiles. |
| `Friendship` | Stores accepted friendships between users. |
| `FriendRequest` | Stores pending friendship requests. |
| `Match` | Stores game sessions and tournament bracket progression. |
| `MatchPlayer` | Stores match participants, scores, and results. |
| `Tournament` | Stores knockout tournaments and their lifecycle. |
| `TournamentParticipant` | Stores user registrations for tournaments. |

### Conventions

- **PK:** Primary Key
- **FK:** Foreign Key
- **UK:** Unique Key
- **UUID:** Used for all primary keys.
- **TIMESTAMPTZ:** PostgreSQL timezone-aware timestamp.
- **Nullable FK:** Represents an optional relationship.
- **Tournament rounds:** Calculated as `log₂(number_of_players)` rather than stored.
- **Online presence:** Managed through Redis instead of PostgreSQL.


### User

Stores user account information, authentication credentials, and profile details.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFF0F6", "primaryTextColor": "#4A3040", "primaryBorderColor": "#E8A5BE", "lineColor": "#D88EAB", "background": "#FFFFFF", "mainBkg": "#FFF0F6", "textColor": "#4A3040"}}}%%
erDiagram
    User {
        uuid id PK
        varchar username UK
        varchar first_name
        varchar last_name
        varchar display_name UK
        varchar email UK
        varchar password
        varchar photo
        timestamptz created_at
        timestamptz updated_at
    }
```

#### Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the user. |
| `username` | Unique username that can be used for login. |
| `first_name` | User's first name (optional). |
| `last_name` | User's last name (optional). |
| `display_name` | Unique public name displayed in the game. |
| `email` | Required, unique email address used for authentication. |
| `password` | Securely hashed password managed by Django. |
| `photo` | Profile avatar, with a default image if none is provided. |
| `created_at` | Timestamp when the account was created. |
| `updated_at` | Timestamp of the last account update. |

#### Design Decisions

- **Primary key:** UUID instead of BIGINT.
- **Authentication:** Email/password authentication is required. Username login and GitHub OAuth are also planned.
- **Username:** Required and unique.
- **Email:** Required and unique.
- **Display name:** Required, unique, and case sensitive. For example, `PongMaster` and `pongmaster` can coexist.
- **Profile names:** `first_name` and `last_name` are optional.
- **Avatar:** Users can upload a profile photo, with a default avatar available.
- **Online presence:** Tracked through Redis rather than stored in PostgreSQL.
- **Timestamps:** PostgreSQL `TIMESTAMPTZ` for timezone-aware dates.
- **Extensibility:** Achievements, levels, and statistics can be added through related models later.


### Friendship & FriendRequest

Friendship stores established relationships between users, while FriendRequest manages pending friendship requests. Both tables use UUID primary keys and reference the User table.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFF0F6", "primaryTextColor": "#4A3040", "primaryBorderColor": "#E8A5BE", "lineColor": "#D88EAB", "background": "#FFFFFF", "mainBkg": "#FFF0F6", "textColor": "#4A3040"}}}%%
erDiagram
    direction TB

    User ||--o{ Friendship : user_1
    User ||--o{ Friendship : user_2
    User ||--o{ FriendRequest : sends
    User ||--o{ FriendRequest : receives

    User {
        uuid id PK
        varchar username UK
    }

    Friendship {
        uuid id PK
        uuid user_1_id FK
        uuid user_2_id FK
        timestamptz created_at
    }

    FriendRequest {
        uuid id PK
        uuid sender_id FK
        uuid receiver_id FK
        timestamptz created_at
    }
```

#### Friendship Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the friendship. |
| `user_1_id` | Foreign key referencing the first user. |
| `user_2_id` | Foreign key referencing the second user. |
| `created_at` | Timestamp when the friendship was established. |

#### FriendRequest Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the friend request. |
| `sender_id` | Foreign key referencing the user sending the request. |
| `receiver_id` | Foreign key referencing the user receiving the request. |
| `created_at` | Timestamp when the request was sent. |

#### Design Decisions

- **Primary keys:** Both tables use UUID primary keys instead of composite primary keys, ensuring better Django ORM compatibility and extensibility.
- **Friendship:** Stores accepted friendships only, without a status field.
- **FriendRequest:** Stores pending friend requests only, without a status field.
- **Request acceptance:** Creates a Friendship and deletes the corresponding FriendRequest.
- **Request rejection:** Deletes the FriendRequest without establishing a friendship.
- **Re-requesting:** Users may send another request after a previous request is rejected.
- **No self-reference:** Users cannot become friends with themselves or send requests to themselves.
- **No duplicates:** Only one friendship or pending request is allowed per unordered user pair.
- **User deletion:** Deleting a user cascades to their friendships and pending requests.
- **Timestamps:** PostgreSQL `TIMESTAMPTZ` is used for creation timestamps.

#### Database Constraints

**Friendship**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (user_1_id) REFERENCES User(id)`
- `FOREIGN KEY (user_2_id) REFERENCES User(id)`
- `CHECK (user_1_id < user_2_id)` — enforces consistent ordering and prevents self-friendships.
- `UNIQUE (user_1_id, user_2_id)` — prevents duplicate friendships.

**FriendRequest**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (sender_id) REFERENCES User(id)`
- `FOREIGN KEY (receiver_id) REFERENCES User(id)`
- `CHECK (sender_id <> receiver_id)` — prevents self-requests.
- `UNIQUE (LEAST(sender_id, receiver_id), GREATEST(sender_id, receiver_id))` — conceptual PostgreSQL expression-based uniqueness, preventing reversed duplicate requests.

#### Relationships

- A User can have zero or many friendships.
- Each Friendship references exactly two Users.
- A User can send and receive multiple friend requests.
- Each FriendRequest references exactly one sender and one receiver.
- The two tables store different lifecycle states, avoiding the need for a `status` field.

#### Application Rules

- Friendship user IDs are stored in a consistent order (`user_1_id < user_2_id`).
- Accepting a request creates a Friendship and deletes the FriendRequest in a single database transaction.
- Rejecting a request deletes the pending FriendRequest.
- Creating a request must check that no friendship or pending request already exists between the users.
- Concurrent friendship operations must be coordinated to avoid conflicting records across both tables.


### Match & MatchPlayer

Match stores game sessions, their status, and tournament progression. MatchPlayer records each participant's score and result, supporting both single-player games against AI and multiplayer games between registered users.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFF0F6", "primaryTextColor": "#4A3040", "primaryBorderColor": "#E8A5BE", "lineColor": "#D88EAB", "background": "#FFFFFF", "mainBkg": "#FFF0F6", "textColor": "#4A3040"}}}%%
erDiagram
    direction TB

    User |o--o{ MatchPlayer : participates
    Match ||--o{ MatchPlayer : contains
    Tournament |o--o{ Match : organizes
    Match o|--o{ Match : advances_to

    User {
        uuid id PK
        varchar username UK
    }

    Match {
        uuid id PK
        varchar game_mode
        varchar status
        timestamptz started_at
        timestamptz finished_at
        uuid tournament_id FK "nullable"
        int round_number "nullable"
        uuid next_match_id FK "nullable"
    }

    MatchPlayer {
        uuid id PK
        uuid match_id FK
        uuid user_id FK "nullable for AI"
        int score
        boolean is_winner
    }

    Tournament {
        uuid id PK
    }
```

#### Match Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the match. |
| `game_mode` | Game mode: `single_player` or `multiplayer`. |
| `status` | Match state: `pending`, `in_progress`, `finished`, or `cancelled`. |
| `started_at` | Timestamp when the match starts (nullable). |
| `finished_at` | Timestamp when the match ends (nullable). |
| `tournament_id` | Optional foreign key referencing the tournament. |
| `round_number` | Round number within a knockout tournament (nullable). |
| `next_match_id` | Optional self-referencing foreign key identifying the next match in the bracket. |

#### MatchPlayer Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the participation record. |
| `match_id` | Foreign key referencing the match. |
| `user_id` | Foreign key referencing the registered user, or `NULL` for an AI opponent. |
| `score` | Points scored by the participant. |
| `is_winner` | Indicates whether the participant won the match. |

#### Design Decisions

- **Primary keys:** Both tables use UUID primary keys.
- **Single-player mode:** One registered user plays against an AI opponent.
- **Multiplayer mode:** Two distinct registered users play against each other.
- **AI representation:** AI opponents are represented by MatchPlayer records with `user_id = NULL`, without creating User accounts.
- **Participant identification:** No separate `participant_type` field is required. A non-null `user_id` identifies a registered human; `NULL` represents AI.
- **Match participants:** Every match must have exactly two participants when gameplay starts.
- **Match results:** Each participant has an individual score and `is_winner` flag.
- **Winner validation:** A normally finished match must have exactly one winner.
- **Tournament support:** Matches can optionally belong to knockout tournaments.
- **Bracket progression:** `round_number` identifies the tournament round, and `next_match_id` identifies where the winner advances.
- **Match history:** Completed matches and participant records provide the basis for user statistics and match history.
- **Timestamps:** PostgreSQL `TIMESTAMPTZ` is used for match timestamps.

#### Database Constraints

**Match**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (tournament_id) REFERENCES Tournament(id)`
- `FOREIGN KEY (next_match_id) REFERENCES Match(id)`
- `CHECK (next_match_id IS NULL OR next_match_id <> id)` — prevents a match from advancing to itself.
- `CHECK (round_number IS NULL OR round_number > 0)` — ensures valid round numbers.
- `CHECK (finished_at IS NULL OR started_at IS NOT NULL)` — a match cannot finish without starting.
- `CHECK (finished_at IS NULL OR finished_at >= started_at)` — prevents invalid time ranges.

**MatchPlayer**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (match_id) REFERENCES Match(id)`
- `FOREIGN KEY (user_id) REFERENCES User(id)` — nullable for AI opponents.
- `UNIQUE (match_id, user_id)` — prevents a registered user from participating twice in the same match.
- `UNIQUE (match_id) WHERE user_id IS NULL` — prevents multiple AI participants in the same match.
- `UNIQUE (match_id) WHERE is_winner = TRUE` — prevents multiple winners in the same match.
- `CHECK (score >= 0)` — prevents negative scores.

#### Relationships

- A User can participate in multiple matches.
- Each MatchPlayer belongs to exactly one Match.
- A MatchPlayer references either one registered User or an AI opponent represented by `NULL`.
- A Tournament can contain multiple Matches.
- A Match can optionally reference the next Match in the knockout bracket.

#### Application Rules

- Match creation and participant assignment must follow the selected game mode.
- Single-player matches require one registered user and one AI participant.
- Multiplayer matches require two distinct registered users.
- Exactly two participants must exist before a match starts.
- A normally finished match must have exactly one winner.
- Pending and cancelled matches must not have a winner.
- Match results and status transitions must be saved atomically within a database transaction.
- Tournament progression must ensure that `next_match_id` references a match in the same tournament and in a subsequent round.
- The backend must handle disconnections and reconnection according to the game rules.


### Tournament & TournamentParticipant

Tournament stores knockout tournament information, registration state, and the eventual winner. TournamentParticipant tracks registered users, allowing players to join or leave before registration closes.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFF0F6", "primaryTextColor": "#4A3040", "primaryBorderColor": "#E8A5BE", "lineColor": "#D88EAB", "background": "#FFFFFF", "mainBkg": "#FFF0F6", "textColor": "#4A3040"}}}%%
erDiagram
    direction TB

    User ||--o{ TournamentParticipant : registers
    Tournament ||--o{ TournamentParticipant : has
    Tournament |o--o{ Match : contains
    User |o--o{ Tournament : wins

    User {
        uuid id PK
        varchar username UK
    }

    Tournament {
        uuid id PK
        varchar name
        varchar state
        int number_of_players
        uuid winner_user_id FK "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    TournamentParticipant {
        uuid id PK
        uuid tournament_id FK
        uuid user_id FK
        timestamptz registered_at
    }

    Match {
        uuid id PK
        uuid tournament_id FK "nullable"
        int round_number "nullable"
        uuid next_match_id FK "nullable"
    }
```

#### Tournament Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the tournament. |
| `name` | Tournament name. |
| `state` | Current tournament lifecycle state. |
| `number_of_players` | Required number of participants (4, 8, 16, 32, etc.). |
| `winner_user_id` | Optional FK referencing the tournament winner. |
| `created_at` | Timestamp when the tournament was created. |
| `updated_at` | Timestamp of the last tournament update. |

#### TournamentParticipant Fields

| Field | Description |
|---|---|
| `id` | Unique UUID identifying the registration. |
| `tournament_id` | FK referencing the tournament. |
| `user_id` | FK referencing the registered user. |
| `registered_at` | Timestamp when the user registered. |

#### Tournament States

| State | Description |
|---|---|
| `open_registration` | Players can register or unregister. |
| `closed_registration` | Registration is closed and the bracket can be prepared. |
| `started` | Tournament matches are in progress. |
| `finished` | Tournament completed and a winner was determined. |
| `cancelled` | Tournament was cancelled before completion. |

#### Design Decisions

- **Primary keys:** Both tables use UUID primary keys.
- **Tournament format:** Single-elimination knockout.
- **Player count:** Supports powers of two starting from 4 (4, 8, 16, 32, etc.).
- **Number of rounds:** Calculated dynamically as `log₂(number_of_players)` rather than stored in the database.
- **Total matches:** A completed knockout bracket contains `number_of_players - 1` matches.
- **Registration:** Users can register and unregister only while registration is open.
- **Multiple tournaments:** A user can register in multiple tournaments simultaneously.
- **Registered player count:** Calculated from TournamentParticipant records rather than stored separately.
- **Winner:** Stored as an optional foreign key to User. It is set when the tournament finishes.
- **Cancellation:** A tournament may be cancelled before completion without deleting its existing registrations or match history.
- **Bracket progression:** Tournament matches use `round_number` and `next_match_id` to represent knockout progression.
- **Timestamps:** PostgreSQL `TIMESTAMPTZ` is used for registration and tournament timestamps.

#### Database Constraints

**Tournament**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (winner_user_id) REFERENCES User(id)`
- `CHECK (number_of_players >= 4 AND (number_of_players & (number_of_players - 1)) = 0)` — conceptually enforces a power-of-two player count; the actual PostgreSQL constraint can use an equivalent supported expression.
- `CHECK (state IN ('open_registration', 'closed_registration', 'started', 'finished', 'cancelled'))`
- `CHECK (state <> 'finished' OR winner_user_id IS NOT NULL)` — finished tournaments must have a winner.
- `CHECK (state <> 'cancelled' OR winner_user_id IS NULL)` — cancelled tournaments cannot have a winner.

**TournamentParticipant**
- `PRIMARY KEY (id)`
- `FOREIGN KEY (tournament_id) REFERENCES Tournament(id)`
- `FOREIGN KEY (user_id) REFERENCES User(id)`
- `UNIQUE (tournament_id, user_id)` — prevents duplicate registration.

#### Relationships

- A User can register for multiple tournaments.
- A Tournament can have multiple registered users.
- TournamentParticipant implements the many-to-many relationship between User and Tournament.
- A Tournament can contain multiple Matches.
- Each tournament Match belongs to one Tournament, while ordinary matches have `tournament_id = NULL`.
- A Tournament can have one winner; a User can win multiple tournaments.

#### Application Rules

- Registration and unregistration are allowed only during `open_registration`.
- Registered participants cannot exceed `number_of_players`.
- Closing registration and starting the tournament require the configured number of participants.
- Registration changes and capacity checks must be handled transactionally to prevent overbooking.
- The backend generates the knockout bracket and calculates the number of rounds from the configured player count.
- A tournament winner must be one of its registered participants and must be the winner of the final match.
- Cancelling a tournament prevents new registrations and matches from starting while preserving its history.
- Tournament state transitions must be validated by the backend.
