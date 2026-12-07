# Spec: Reviews

## Overview
Students have no way to say what they think of Science Nest, and the frontend has nothing to show visitors on a "What our students say" section. This feature lets a registered student write one review of the service as a whole: a 1–5 star rating and a written comment. The student can read, edit and delete their own review at `/reviews/me/`; deleting it lets them write a new one. A review stays hidden until an admin approves it in the Django admin, and is hidden again whenever the student changes it. Approved reviews are listed publicly at `GET /reviews/`, with the reviewer shown only as "first name + last initial". It is built now because it needs only the `Student` profile (feature 1) and touches no booking rule, so it can sit beside the finished booking features in an app of its own.

## Depends on
- `.claude/specs/01-users.md` — the `Student` profile, JWT authentication and the user's `first_name` / `last_name`.
- `.claude/specs/03-weekly-classes.md` — only for `classes.permissions.IsStudent`, which this feature reuses.

Both are implemented. No booking model (`WeeklyClass`, `TrialLesson`) is involved.

## Requirements
From Product requirements 7 (Reviews) in `CLAUDE.md`:

1. A student reviews the Science Nest service as a whole, not a subject or a class.
2. A review has a `rating`, a whole number from 1 to 5, and a `comment`, plain text of at most 1000 characters. Both are required; a comment that is empty or only whitespace is rejected.
3. A review belongs to a Student, not directly to the user. Any registered student can write one, whether or not they have booked a class or a trial lesson.
4. Every review route except the public list needs a logged-in student: anonymous is 401, a logged-in user without a Student gets 403.
5. Deleting the student (or their user) deletes their review.
6. Each student can write only one review. A second is rejected with 400 on the server and backed by a database uniqueness constraint: the one-to-one from the review to the Student.
7. The student reads, edits (`PUT` / `PATCH`) and deletes their own review at `/reviews/me/`. While they have none, every method on `/reviews/me/` is a 404. Deleting it lets them write a new one.
8. A new review is hidden (`approved` false) until an admin approves it in the Django admin.
9. When the student changes the rating or the comment, the review is hidden again (`approved` false) until an admin re-approves it.
10. `approved` is read-only in the API.
11. `GET /reviews/` is public: anyone, logged in or not, lists the approved reviews, newest first, as `id`, `rating`, `comment`, `reviewer_name` and `created_at`.
12. The public list never includes an unapproved review, the student's own included, and never returns the reviewer's username, email, phone number, user id or student id.
13. `reviewer_name` is the reviewer's first name and the first letter of their last name with a full stop (`Ali K.` for Ali Khan). It is worked out on every request, never stored, so it follows a change of name.
14. `/reviews/me/` returns `id`, `rating`, `comment`, `approved`, `created_at` and `updated_at`.
15. There is no average rating and no route that retrieves one review by its id. (Pagination was added afterwards on `refactor/reviews`; see Requirements 33.)
16. In the Django admin an admin approves or un-approves a review, edits its rating and comment, and deletes it. An admin's edit does not change `approved`.

Decisions the user made on points the request left open (recorded in `CLAUDE.md` above):

17. **Content** — stars and text, both required (not stars with optional text, not text only).
18. **Public** — reviews are shown on the website to everyone, not only to their author.
19. **Who writes** — any registered student, not only students who have had a lesson.
20. **Approval** — hidden until approved, and hidden again after the student edits it.
21. **Length** — at most 1000 characters.
22. **Name shown** — "Ali K.", not "Ali" or "Ali Khan".
23. **No average** — the public list gives no average rating; the frontend can work out an average itself.
24. **Admin edits** — the admin can change the rating and the comment, not only approve or delete.

Choices of this spec that follow the earlier features:

25. **Unchanged edit** — a `PUT` / `PATCH` whose `rating` and `comment` equal the stored ones (e.g. a frontend resending the form untouched) does not hide an approved review. Only an actual change of either field sets `approved` to false.
26. **Missing names** — a registered student always has both names (registration requires them), but a Student added to an admin-created user may not. With an empty last name `reviewer_name` is the first name alone (`Ali`); with an empty first name it is `Student`. It never falls back to the username or email.
27. **Whitespace** — surrounding whitespace in `comment` is trimmed before it is stored and before the length check (DRF's `CharField` default, `trim_whitespace=True`), so a whitespace-only comment is empty and rejected. Line breaks inside the comment are kept.
28. **Dates** — `created_at` is set once when the review is written; `updated_at` changes on every save, an admin's included. Both are ISO 8601 in UTC, ending in `Z`, as everywhere in the API. Deleting a review and writing a new one gives a new `id` and `created_at`.
29. **Order** — newest `created_at` first, then highest `id` first for ties. An edit and re-approval does not move a review to the top.
30. **Create response** — `POST /reviews/` answers 201 with the `/reviews/me/` shape (`approved: false`).
31. **No create on PUT** — `PUT /reviews/me/` with no review is a 404; it does not create one. Reviews are created only with `POST /reviews/`.
32. **Status codes** — `DELETE /reviews/me/` answers 204. A second `POST /reviews/` is a 400 with `non_field_errors: ["You have already written a review."]`. Unsupported methods (`PUT` / `PATCH` / `DELETE /reviews/`, `POST /reviews/me/`) answer 405.

Added after the feature was built (branch `refactor/reviews`, at the user's request):

33. **Pagination** — `GET /reviews/` is paginated, 10 reviews a page, selected with `?page=N` (page 1 when no page is given). The response is DRF's page-number envelope, `{"count", "next", "previous", "results"}`: `count` is the total number of approved reviews, `next` / `previous` are absolute URLs of the neighbouring pages or `null`, and `results` holds the page's reviews, each with the five public fields, in the order of Requirements 29. A page past the last one, or a non-integer `page`, is a 404 (DRF's "Invalid page."). The page size is fixed; there is no `page_size` query parameter. With no approved reviews the response is `{"count": 0, "next": null, "previous": null, "results": []}` with 200. `/reviews/me/` and `POST /reviews/` are not paginated.

## Deferred rules
No deferred rules, and no earlier spec deferred a rule to this one.

## Routes
- `GET /reviews/` — the approved reviews of every student, newest first — public
- `POST /reviews/` — write the logged-in student's one review — authenticated student
- `GET /reviews/me/` — the logged-in student's own review, approved or not — authenticated student
- `PUT /reviews/me/` — replace its rating and comment — authenticated student
- `PATCH /reviews/me/` — change its rating or comment — authenticated student
- `DELETE /reviews/me/` — delete it, so a new one can be written — authenticated student

For every route except `GET /reviews/`: an anonymous request returns 401 and an authenticated user without a Student returns 403. `GET /reviews/` returns 200 for anyone, with or without a token. There is no `/reviews/{id}/`.

## Models and database changes
A new app, `reviews`, holds the model: a review is not a class or a booking, so it does not belong in `classes`. It is added to `INSTALLED_APPS` after `classes` (its model points at `classes.Student`).

`reviews.Review`:
- `student` — `OneToOneField("classes.Student", on_delete=models.CASCADE, related_name="review")`. The one-to-one is the one-review-per-student constraint (Requirements 6); deleting the student or the user deletes the review.
- `rating` — `PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])`.
- `comment` — `CharField(max_length=1000)` (the length in a constant, `COMMENT_MAX_LENGTH`), so the limit is a column limit as well as a validator. Not `blank=True`. Edited in the admin in a multi-line box (see Admin).
- `approved` — `BooleanField(default=False)`.
- `created_at` — `DateTimeField(auto_now_add=True)`.
- `updated_at` — `DateTimeField(auto_now=True)`.

`Meta`:
- `ordering = ["-created_at", "-id"]`
- `constraints`:
  - `CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_between_1_and_5")`
  - `CheckConstraint(condition=~Q(comment=""), name="review_comment_not_empty")`

`__str__` reads like `"5★ by ali (approved)"` / `"(pending)"`: the student, the rating and the approval state, for the admin.

The migration `reviews/migrations/0001_initial.py` is generated with `uv run python manage.py makemigrations reviews`. `Student`, `core.User` and every `classes` model are unchanged; no `classes` migration.

## Serializers and validation
In `reviews/serializers.py`.

`reviews.serializers.PublicReviewSerializer` (`ModelSerializer`, output only):
- `fields = ["id", "rating", "comment", "reviewer_name", "created_at"]`, all read-only.
- `reviewer_name` — `SerializerMethodField`, built from `review.student.user.first_name` and `last_name` (Requirements 13, 26). The name logic is a single function or model property (e.g. `Review.reviewer_name`), not repeated.
- Never `fields = "__all__"`, and no nested student or user.

`reviews.serializers.MyReviewSerializer` (`ModelSerializer`):
- `fields = ["id", "rating", "comment", "approved", "created_at", "updated_at"]`
- `read_only_fields = ["id", "approved", "created_at", "updated_at"]`. `student` is not a field: it is set from `request.user.student` in the view.
- `rating` — required, an integer from 1 to 5: a value outside it, a decimal such as `4.5`, or a missing value is a 400 on `rating` (model validators, mapped by `ModelSerializer`).
- `comment` — required, trimmed, 1–1000 characters: missing, empty, whitespace-only or longer is a 400 on `comment`.
- `validate()` — on create only, if the request's student already has a review: 400 `{"non_field_errors": ["You have already written a review."]}` (`REVIEW_ALREADY_WRITTEN_MESSAGE`).
- `create()` — `approved` is always false (the model default; any `approved` in the body is ignored as read-only).
- `update()` — if the validated `rating` or `comment` differs from the stored value, set `approved = False` before saving (Requirements 9, 25).
- `save()` — wrapped in `transaction.atomic()`. Two `POST`s from one student can both pass `validate()`; the second then hits the one-to-one's unique index. That `IntegrityError` is turned into the same 400 `non_field_errors` message, as `TrialLessonSerializer.save()` does for a second trial lesson; any other `IntegrityError` is re-raised.

Where each rule is enforced:

| Rule | Serializer | Database |
| --- | --- | --- |
| Rating 1–5 | model validators on the field | `review_rating_between_1_and_5` |
| Comment required, ≤ 1000 | `CharField` `max_length`, `allow_blank=False` | `varchar(1000)`, `review_comment_not_empty` |
| One review per student | `validate()` | one-to-one unique index |
| Approved read-only | `read_only_fields` | — |
| Edit hides the review | `update()` | — |

Error messages live in `reviews/constants.py` with the constraint names, as `classes/constants.py` does.

## Views and URLs
`reviews.views.ReviewViewSet`:
- Base: `mixins.ListModelMixin`, `mixins.CreateModelMixin` and `viewsets.GenericViewSet`. Not a `ModelViewSet`: there is no `/reviews/{id}/`, and the student's own review is at `/reviews/me/` because a student has at most one, like Djoser's `/auth/users/me/`.
- `get_permissions()`: `list` → `[AllowAny()]`; every other action → `[IsAuthenticated(), IsStudent()]`, in that order (`IsStudent` imported from `classes.permissions`). `permission_classes` is also set on the class to `[IsAuthenticated, IsStudent]`, so a new action is closed by default.
- `get_queryset()`: for `list`, `Review.objects.filter(approved=True).select_related("student__user")` in the model's ordering; for every other action, `Review.objects.filter(student=self.request.user.student)`. The student is always `request.user.student`, never an id from the path, query string or body.
- `get_serializer_class()`: `PublicReviewSerializer` for `list`, `MyReviewSerializer` otherwise.
- `perform_create()`: `serializer.save(student=self.request.user.student)`.
- `me` — `@action(detail=False, methods=["get", "put", "patch", "delete"])`: loads the student's review with `get_object_or_404` on the scoped queryset (404 when there is none), then retrieves, updates (`partial=True` for `PATCH`) or deletes it (204). The same object-level permission check as a detail route is run (`self.check_object_permissions`).
- `pagination_class = ReviewPagination` (`reviews/pagination.py`, a `PageNumberPagination` with `page_size = REVIEWS_PAGE_SIZE` = 10 from `reviews/constants.py`); it applies only to `list`. No default pagination class is set in `REST_FRAMEWORK`, so no other route changes.
- No filters, no throttle.

`reviews/urls.py`: a `SimpleRouter` with `router.register("reviews", ReviewViewSet, basename="review")`, giving `/reviews/` and `/reviews/me/`.

`config/urls.py`: `path("", include("reviews.urls"))`, beside `classes.urls`, so the routes have no app prefix.

## Admin
`reviews/admin.py` registers `Review`:
- `list_display`: student, rating, a short preview of the comment, `approved`, `created_at`.
- `list_filter`: `approved`, `rating`. No `date_hierarchy` (see Environment in `CLAUDE.md`); a `created_at` date filter is fine.
- `list_editable = ("approved",)` and two actions, "Approve selected reviews" and "Un-approve selected reviews", so reviews can be approved in bulk.
- `search_fields`: the student's username, email, first and last name, and the comment.
- `list_select_related = ("student__user",)`; `student` as `autocomplete_fields` (`StudentAdmin` already has `search_fields`).
- `readonly_fields = ("created_at", "updated_at")`.
- The admin can edit `rating`, `comment` and `approved` (Requirements 16, 24). `comment` uses a `Textarea` widget through a `ModelForm`, so it is edited in a multi-line box. Saving in the admin does not reset `approved`: only the API's `update()` does.
- An admin can add a review for a student who has none; the one-to-one rejects a second one with Django's own unique error.
- `created_at` is shown in Asia/Karachi by `AdminTimezoneMiddleware` like every admin datetime; nothing to add.

Approving is admin-only: the API has no route or field that approves a review.

## Files to change
- `config/settings.py` — add `"reviews"` to `INSTALLED_APPS`, after `"classes"`
- `config/urls.py` — include `reviews.urls` at the root
- `CLAUDE.md`:
  - "Implemented vs Stub Routes": the six Reviews routes go from Stub to Implemented
  - the Product requirements opening line: requirements 1–7 are built
  - Architecture: a `reviews/` entry (the `Review` model, `ReviewViewSet` with its public `list` and `me` action, reuse of `classes.permissions.IsStudent`, approval reset in `MyReviewSerializer.update()`, `reviews/constants.py`)
  - Testing: the per-app `tests/` note gains `reviews/tests/`
- `.claude/agents/nest-test-writer.md` — `reviews/` joins the apps, `/reviews/` the URLs, `test_reviews.py` the file names, and a **Reviews** block of rules is added beside **Slots availability**
- `.claude/agents/nest-security-reviewer.md` — the apps list gains `reviews/`; add the rules: `GET /reviews/` is the only `AllowAny` route besides subjects and lists only approved reviews with only the five public fields; every other review route needs `IsAuthenticated` + `IsStudent`; the student's review comes only from `request.user.student`; `approved` cannot be written through the API
- `.claude/agents/nest-quality-reviewer.md` — the apps list gains `reviews/`; add the rules: reviews live in their own app, `reviewer_name` is built in one place, and the approval reset happens only in the API's update
- Any other command or agent file that turns out to carry these rules gets the same update

Already done when this spec was written: requirement 7 in `CLAUDE.md`, the API conventions scoping bullet, the feature table row, the Stub route table, and the `reviews` rows in `.claude/commands/create-spec.md`, `test-feature.md` and `code-review-feature.md`.

## Files to create
- `reviews/__init__.py`
- `reviews/apps.py` — `ReviewsConfig`
- `reviews/models.py` — `Review`
- `reviews/constants.py` — `COMMENT_MAX_LENGTH`, `REVIEW_ALREADY_WRITTEN_MESSAGE`, the constraint names
- `reviews/serializers.py` — `PublicReviewSerializer`, `MyReviewSerializer`
- `reviews/views.py` — `ReviewViewSet`
- `reviews/urls.py` — the router
- `reviews/pagination.py` — `ReviewPagination` (added on `refactor/reviews`)
- `reviews/admin.py` — `ReviewAdmin`
- `reviews/migrations/__init__.py` and `reviews/migrations/0001_initial.py` (generated)
- `reviews/tests/__init__.py` — empty, so the package exists; delete the `tests.py` stub if `startapp` is used

`reviews/tests/test_reviews.py` is created later by `/test-feature reviews`, not during implementation.

## New dependencies
No new dependencies.

## Rules for implementation
- Money is stored in `DecimalField`, never `FloatField` (no money in this feature)
- Reference the user via `settings.AUTH_USER_MODEL` / `get_user_model()`, never `django.contrib.auth.models.User`
- Every view declares its own `permission_classes`; no default permission class is set
- Booking querysets are scoped to `request.user`; timeslot clash checks look at every user's bookings
- Booking rules are enforced on the server in serializers/models, backed by a database constraint where possible
- Prefer `ModelViewSet` on a DRF router; subjects use `ReadOnlyModelViewSet`
- No teacher- or admin-facing endpoints; register every model in `admin.py` instead
- No templates or server-rendered pages
- Update the "Implemented vs Stub Routes" tables in `CLAUDE.md` in the same change
- A student's review is reached only through `request.user.student`; no route takes a review id, student id or user id
- `GET /reviews/` is the only `AllowAny` action of the viewset; every other action, including any added later, needs `IsAuthenticated` + `IsStudent`
- The public list filters on `approved=True` in the queryset, not in the serializer or the view's loop
- The public serializer lists its five fields by hand; it never nests the student or the user and never returns a username, email, phone number or id other than the review's own
- `reviewer_name` is never stored and never falls back to the username or email
- `approved` is read-only in the API; only the admin sets it to true. The API sets it to false on create and when an update actually changes `rating` or `comment`
- One review per student is enforced in `validate()` and by the one-to-one; a race on the one-to-one returns the same 400, not a 500
- The comment is plain text: stored as typed (after trimming), with no HTML or Markdown processing
- Use `CharField(max_length=1000)` for `comment`, not an unbounded `TextField`
- Do not change `/classes/`, `/trial-lessons/`, `/schedule/`, `/availability/`, `/subjects/` or `/auth/...`, their serializers or their validation
- No average rating, no filters and no throttle on the routes. The public list is paginated 10 a page (Requirements 33); the only count is the pagination envelope's `count`. Pagination is set on `ReviewViewSet` only, never as a `REST_FRAMEWORK` default
- Do not write tests during implementation

## Tests
Covered by `reviews/tests/test_reviews.py`, written and run with `/test-feature reviews`, not as part of implementation. A test student is `baker.make(get_user_model(), first_name=..., last_name=...)` plus `baker.make(Student, user=user)`; a user without a Student is `baker.make(get_user_model())`. Reviews are built with `baker.make(Review, student=..., rating=..., comment=..., approved=...)`. One class per action (`TestListReviews`, `TestCreateReview`, `TestRetrieveMyReview`, `TestUpdateMyReview`, `TestDeleteMyReview`). It must cover:
- Access:
  - `GET /reviews/` returns 200 for an anonymous request, a user without a Student and a student
  - `POST /reviews/` and every method on `/reviews/me/` return 401 for an anonymous request and 403 for a user without a Student
  - unsupported methods (`PUT` / `PATCH` / `DELETE /reviews/`, `POST /reviews/me/`) return 405 for a student
  - `GET /reviews/{id}/` returns 404 (no such route)
- Public list:
  - lists only approved reviews; an unapproved review, the requesting student's own included, is not listed
  - each item has exactly `id`, `rating`, `comment`, `reviewer_name` and `created_at`; no username, email, phone number, student or user id anywhere in the response
  - `reviewer_name` is `"Ali K."` for Ali Khan; `"Ali"` with an empty last name; `"Student"` with an empty first name; it changes after the user's name changes
  - newest `created_at` first
  - with no approved reviews, `{"count": 0, "next": null, "previous": null, "results": []}` with 200
  - pagination: the response has exactly `count`, `next`, `previous` and `results`; with 25 approved reviews page 1 and page 2 hold 10 each and page 3 holds 5, `count` is 25 on every page, `next` / `previous` link the neighbouring pages and are `null` at the ends, and the pages together hold every approved review exactly once in newest-first order; unapproved reviews are not counted; `?page=4` (past the end), `?page=0` and `?page=abc` are 404; `?page_size=50` is ignored (still 10)
- Create:
  - a valid rating and comment returns 201 with exactly `id`, `rating`, `comment`, `approved`, `created_at`, `updated_at`, and `approved` false, and the review belongs to the requesting student
  - `approved: true` in the body is ignored: the review is stored unapproved
  - a `student` or `user` in the body is ignored: the review belongs to the requesting student
  - rating 0, 6, -1, 4.5, a string, or missing returns 400 on `rating`
  - comment missing, empty, whitespace-only, or 1001 characters returns 400 on `comment`; exactly 1000 characters returns 201
  - surrounding whitespace in the comment is trimmed
  - a student with no booking can write one
  - a second review returns 400 with "You have already written a review." in `non_field_errors`, and the first is unchanged — also when the first is approved
  - the new review does not appear in `GET /reviews/` until it is approved
- Retrieve mine:
  - returns 200 with the student's review, approved or not
  - returns 404 when the student has none, even while other students have reviews
  - never returns another student's review
- Update mine:
  - `PATCH` of the rating or comment returns 200 and saves it
  - changing the rating or the comment of an approved review sets `approved` false, and it disappears from `GET /reviews/`
  - a `PUT` / `PATCH` with the same rating and comment leaves an approved review approved
  - `approved: true` in the body is ignored
  - the same validation as create (rating, comment) returns 400
  - `PUT` / `PATCH` returns 404 when the student has no review
- Delete mine:
  - returns 204 and deletes only the student's own review
  - afterwards `GET /reviews/me/` is 404 and the student can `POST /reviews/` again (201)
  - returns 404 when the student has none
- Cascade: deleting the user deletes the Student and the review

## Definition of done
- [ ] `uv run python manage.py makemigrations --check` reports no missing migrations
- [ ] Each route returns the expected status for an anonymous request: `GET /reviews/` 200; `POST /reviews/` and `GET` / `PUT` / `PATCH` / `DELETE /reviews/me/` 401
- [ ] The feature's routes are marked Implemented in `CLAUDE.md`
- [ ] A superuser's token gets 403 on `POST /reviews/` and `GET /reviews/me/`, and 200 on `GET /reviews/`
- [ ] A student posts `{"rating": 5, "comment": "Great tutor!"}` and gets 201 with `approved: false`; `GET /reviews/` does not list it
- [ ] A second `POST /reviews/` from the same student returns 400 "You have already written a review."
- [ ] After ticking `approved` in the Django admin, `GET /reviews/` lists it with `reviewer_name` like `"Ali K."` and no other student data
- [ ] `PATCH /reviews/me/` with a new comment returns `approved: false` and the review leaves `GET /reviews/`
- [ ] Editing the comment in the Django admin keeps the review approved
- [ ] `DELETE /reviews/me/` returns 204, then `POST /reviews/` returns 201 again
- [ ] Inserting a review with rating 6 directly in the database fails on `review_rating_between_1_and_5`
- [ ] `uv run pytest reviews/tests/test_reviews.py` passes (after `/test-feature reviews`)
- [ ] `uv run pytest` passes (no existing test changes)
