from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .constants import (
    COMMENT_MAX_LENGTH,
    COMMENT_NOT_EMPTY_CONSTRAINT_NAME,
    RATING_CONSTRAINT_NAME,
    RATING_MAX,
    RATING_MIN,
)


class Review(models.Model):
    # One per student: the one-to-one is the uniqueness constraint.
    student = models.OneToOneField(
        "classes.Student",
        on_delete=models.CASCADE,
        related_name="review",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(RATING_MIN),
            MaxValueValidator(RATING_MAX),
        ],
    )
    # Plain text, stored as typed. A CharField, so the limit is a column
    # limit too.
    comment = models.CharField(max_length=COMMENT_MAX_LENGTH)
    # Set only in the Django admin; the API resets it when the student
    # changes the review.
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    rating__gte=RATING_MIN, rating__lte=RATING_MAX
                ),
                name=RATING_CONSTRAINT_NAME,
            ),
            models.CheckConstraint(
                condition=~models.Q(comment=""),
                name=COMMENT_NOT_EMPTY_CONSTRAINT_NAME,
            ),
        ]

    @property
    def reviewer_name(self):
        # "Ali K." for Ali Khan; never the username or email.
        user = self.student.user
        first_name = user.first_name.strip()
        last_name = user.last_name.strip()
        if not first_name:
            return "Student"
        if not last_name:
            return first_name
        return f"{first_name} {last_name[0]}."

    def __str__(self):
        state = "approved" if self.approved else "pending"
        return f"{self.rating}★ by {self.student} ({state})"
