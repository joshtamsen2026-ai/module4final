# Module 4 Project — Part 2: Study Tracker API Design

**Author:** Joshua Tamsen  
**Date:** December 8, 2026

## Application description

Study Tracker lets students record when and how long they study each course, with optional notes. Students set weekly hour goals per course and review their study time against those goals. The API provides a shared course catalog and keeps each student's sessions, goals, and progress private.

**API base URL:** `https://api.studytracker.example/v1`  
**Conventions:** JSON request and response bodies; UTC ISO 8601 datetimes; IDs are opaque strings. Collection endpoints are paginated with `limit` (default 20, max 100) and `cursor`.

## Section 1 — Resources

| Resource | Key attributes and types |
| --- | --- |
| Student | `id: string`, `name: string`, `email: string`, `is_active: boolean`, `created_at: datetime` |
| Course | `id: string`, `code: string`, `name: string`, `description: string`, `is_active: boolean`, `created_at: datetime` |
| Study Session | `id: string`, `student_id: string`, `course_id: string`, `started_at: datetime`, `duration_minutes: integer`, `notes: string or null`, `created_at: datetime`, `updated_at: datetime` |
| Goal | `id: string`, `student_id: string`, `course_id: string`, `week_start: date`, `target_hours: number`, `created_at: datetime`, `updated_at: datetime` |
| Enrollment | `student_id: string`, `course_id: string`, `enrolled_at: datetime` (links one student to one course) |

`week_start` is the Monday date in UTC for that goal week. A student's goal for a course and week is unique. Session duration must be an integer from 1 through 1,440 minutes.

## Section 2 — Relationships

- **Student ↔ Course:** Many-to-many through Enrollment. A student may enroll in several courses, and a course may have many students. The nested sub-collection `/students/{student_id}/courses` manages this link, and a student may log sessions and set goals only for courses they are enrolled in.
- **Student → Study Session:** One-to-many. Every session has exactly one owning student; a student may have many sessions.
- **Course → Study Session:** One-to-many. Every session records exactly one course; a course may have many sessions.
- **Student → Goal:** One-to-many. A student may set goals for multiple courses and weeks; each goal belongs to one student and one course.
- **Course → Goal:** One-to-many. A course can appear in goals for many students and weeks.

## Section 3 — Complete endpoint list

All paths below are relative to the base URL. “Student” access means the authenticated student may access only their own record and related data. Course reads are public. Creating, replacing, and deleting Course and Student records is administrator-only; students manage their own enrollments, sessions, and goals.

| Method | URI | Description | Access |
| --- | --- | --- | --- |
| GET | `/students` | List students (paginated; administrators only). | Admin |
| GET | `/students/{student_id}` | Get a student profile; students may read their own profile. | Owner or admin |
| POST | `/students` | Create a student account. | Admin |
| PUT | `/students/{student_id}` | Replace a student's editable profile fields. | Admin |
| DELETE | `/students/{student_id}` | Deactivate a student account; historical records remain. | Admin |
| GET | `/courses` | List active courses (paginated). | Public |
| GET | `/courses/{course_id}` | Get one active course. | Public |
| POST | `/courses` | Create a course. | Admin |
| PUT | `/courses/{course_id}` | Replace a course's editable fields. | Admin |
| DELETE | `/courses/{course_id}` | Deactivate a course; historical records remain. | Admin |
| GET | `/students/{student_id}/courses` | List the courses a student is enrolled in. | Owner or admin |
| PUT | `/students/{student_id}/courses/{course_id}` | Enroll the student in an active course; repeating the call changes nothing. | Owner or admin |
| DELETE | `/students/{student_id}/courses/{course_id}` | Unenroll from a course; past sessions and goals are kept. | Owner or admin |
| GET | `/study_sessions` | List the authenticated student's sessions (paginated). | Student |
| GET | `/study_sessions?course_id={course_id}&from={datetime}&to={datetime}` | **Filtering:** the caller's sessions for one course and/or a date range. | Student |
| GET | `/study_sessions/{session_id}` | Get one session owned by the authenticated student. | Owner or admin |
| POST | `/study_sessions` | Log a study session for an enrolled course. | Student |
| PUT | `/study_sessions/{session_id}` | Replace an owned session's course, start time, duration, and notes. | Owner or admin |
| DELETE | `/study_sessions/{session_id}` | Delete an owned session. | Owner or admin |
| GET | `/goals` | List the authenticated student's goals (paginated). | Student |
| GET | `/goals/{goal_id}` | Get one goal owned by the authenticated student. | Owner or admin |
| POST | `/goals` | Create a weekly goal for an enrolled course. | Student |
| PUT | `/goals/{goal_id}` | Replace an owned goal's course, week, and target hours. | Owner or admin |
| DELETE | `/goals/{goal_id}` | Delete an owned goal. | Owner or admin |
| GET | `/students/{student_id}/progress?week_start=2026-12-07` | Return one week's study totals and per-course goal progress; a student may pass `me` as `student_id`. | Owner or admin |

**Filtering endpoint:** `GET /study_sessions?course_id=course_42&from=2026-12-01T00:00:00Z&to=2026-12-08T00:00:00Z` returns only sessions for the caller matching the course and half-open UTC time range (`from` inclusive, `to` exclusive). Filters may be combined; invalid dates or `from >= to` return `400 Bad Request`.

## Section 4 — Request/response schemas

All examples show JSON types explicitly through representative values. IDs are strings, durations are integers, hours are numbers, booleans are JSON booleans, and datetimes use UTC ISO 8601 strings.

### POST `/study_sessions` — create a session

**Request body (client sends):**

```json
{
  "course_id": "course_42",
  "started_at": "2026-12-08T17:00:00Z",
  "duration_minutes": 50,
  "notes": "Reviewed chapter 4 and completed practice problems."
}
```

`course_id` and `started_at` are strings, `duration_minutes` is an integer, and `notes` is a string or `null`. The server derives `student_id` from the access token; clients cannot set it.

**Success response (201 Created):**

```json
{
  "data": {
    "id": "session_981",
    "student_id": "student_17",
    "course_id": "course_42",
    "started_at": "2026-12-08T17:00:00Z",
    "duration_minutes": 50,
    "notes": "Reviewed chapter 4 and completed practice problems.",
    "created_at": "2026-12-08T17:52:10Z",
    "updated_at": "2026-12-08T17:52:10Z"
  }
}
```

### POST `/goals` — create a weekly course goal

**Request body (client sends):**

```json
{
  "course_id": "course_42",
  "week_start": "2026-12-07",
  "target_hours": 3.5
}
```

`course_id` is a string, `week_start` is a date string (Monday), and `target_hours` is a number greater than zero.

**Success response (201 Created):**

```json
{
  "data": {
    "id": "goal_206",
    "student_id": "student_17",
    "course_id": "course_42",
    "week_start": "2026-12-07",
    "target_hours": 3.5,
    "created_at": "2026-12-08T18:00:00Z",
    "updated_at": "2026-12-08T18:00:00Z"
  }
}
```

### GET `/courses` — list courses

**Success response (200 OK):**

```json
{
  "data": [
    {
      "id": "course_42",
      "code": "BIO-101",
      "name": "Biology",
      "description": "Introduction to biology",
      "is_active": true,
      "created_at": "2026-01-10T09:00:00Z"
    }
  ],
  "page": { "next_cursor": null, "limit": 20 }
}
```

`id`, `code`, `name`, and `description` are strings; `is_active` is a boolean; `created_at` is a datetime string. `page.next_cursor` is a string, or `null` on the last page, and `page.limit` is an integer.

### GET `/students/{student_id}/progress?week_start=2026-12-07` — weekly progress

**Success response (200 OK):**

```json
{
  "data": {
    "student_id": "student_17",
    "week_start": "2026-12-07",
    "total_study_minutes": 230,
    "goals_met": 0,
    "courses": [
      {
        "course_id": "course_42",
        "course_name": "Biology",
        "studied_minutes": 150,
        "goal_minutes": 210,
        "completion_percent": 71.4,
        "goal_met": false
      },
      {
        "course_id": "course_51",
        "course_name": "Chemistry",
        "studied_minutes": 80,
        "goal_minutes": null,
        "completion_percent": null,
        "goal_met": false
      }
    ]
  }
}
```

`student_id`, `course_id`, and `course_name` are strings; `week_start` is a date string. `total_study_minutes`, `goals_met`, and `studied_minutes` are integers. `goal_minutes` is an integer, or `null` when the student set no goal for that course. `completion_percent` is a number or `null`, and `goal_met` is a boolean.

## Section 5 — Authentication and authorization

**Method:** OAuth 2.0 bearer access tokens over HTTPS. The identity provider authenticates users; the API validates the token and obtains the student ID and role from trusted claims. This avoids sending passwords with each request and supports scoped access.

| Endpoint group | Public or protected | Authorization rule |
| --- | --- | --- |
| `GET /courses`, `GET /courses/{course_id}` | Public | Only active catalog data is exposed. |
| `GET /students` and administrative student operations | Protected | Admin role required. |
| `GET /students/{student_id}` | Protected | Student can read their own profile; admins can read any. |
| `GET /study_sessions` (including filters), `POST /study_sessions`, `GET /goals`, `POST /goals` | Protected | Student role required; identity is taken from the token. |
| `GET /students/{student_id}/progress` and enrollment under `/students/{student_id}/courses` | Protected | Owner or admin only. |
| Read/update/delete a session or goal by ID | Protected | Owner or admin only. Non-owners receive `404` to avoid revealing whether a private record exists. |
| Course create/update/delete | Protected | Admin role required. |

Missing, expired, or invalid credentials return `401 Unauthorized`. A valid token without the required role returns `403 Forbidden`. The API never trusts a client-provided `student_id` for ownership.

## Section 6 — Error responses for `POST /study_sessions`

Every documented outcome for this operation is listed below. Errors use a consistent body: `{"error":{"code":"...","message":"...","details":{}}}`. Internal exception details and credentials are never returned.

| Status | Meaning |
| --- | --- |
| `201 Created` | Session passed validation and was stored; response includes its generated ID and representation. |
| `400 Bad Request` | Malformed JSON, missing required field, invalid field type/date format, or invalid value such as `duration_minutes` outside 1–1440. |
| `401 Unauthorized` | Missing, expired, or invalid access token. |
| `403 Forbidden` | Authenticated identity lacks the student role or account is disabled. |
| `404 Not Found` | Course does not exist or is not available to this student; response does not expose which condition applies. |
| `409 Conflict` | An `Idempotency-Key` was already used with a different request body. |
| `415 Unsupported Media Type` | Request body is not sent as `application/json`. |
| `422 Unprocessable Content` | Validly structured fields violate a business rule, such as a start time in the future. |
| `429 Too Many Requests` | Student exceeded the API request rate; response includes `Retry-After`. |
| `500 Internal Server Error` | Unexpected server error; client may retry only if it can safely determine whether the request was committed. |
| `503 Service Unavailable` | Temporary service outage or maintenance; response may include `Retry-After`. |

For a network timeout after sending the request, the client should query session history before retrying to avoid duplicate logs. The API may support an `Idempotency-Key` header for safe client retries.
