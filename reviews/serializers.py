from django.db import IntegrityError, transaction
from rest_framework import serializers

from .constants import REVIEW_ALREADY_WRITTEN_MESSAGE
from .models import Review


class PublicReviewSerializer(serializers.ModelSerializer):
    # What anyone may see of an approved review: nothing of the student but
    # the shortened name.
    reviewer_name = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "rating", "comment", "reviewer_name", "created_at"]
        read_only_fields = fields

    def get_reviewer_name(self, review):
        return review.reviewer_name


class MyReviewSerializer(serializers.ModelSerializer):
    # The logged-in student's own review, approved or not.
    class Meta:
        model = Review
        fields = [
            "id",
            "rating",
            "comment",
            "approved",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "approved", "created_at", "updated_at"]

    def validate(self, attrs):
        if self.instance is None and self._student_has_review():
            raise serializers.ValidationError(REVIEW_ALREADY_WRITTEN_MESSAGE)
        return attrs

    def update(self, instance, validated_data):
        # A changed review waits for the admin again; an unchanged resend
        # keeps it approved.
        changed = any(
            validated_data.get(field, getattr(instance, field))
            != getattr(instance, field)
            for field in ("rating", "comment")
        )
        if changed:
            validated_data["approved"] = False
        return super().update(instance, validated_data)

    def save(self, **kwargs):
        # Two requests from one student can pass validate() together; the
        # second then hits the one-to-one's unique index. Any other integrity
        # failure is not that.
        creating = self.instance is None
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError as exc:
            if creating and self._student_has_review():
                raise serializers.ValidationError(
                    {"non_field_errors": [REVIEW_ALREADY_WRITTEN_MESSAGE]}
                ) from exc
            raise

    def _student_has_review(self):
        student = self.context["request"].user.student
        return Review.objects.filter(student=student).exists()
