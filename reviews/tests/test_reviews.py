from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from model_bakery import baker
from rest_framework import status
import pytest

from classes.models import Student
from reviews.models import Review


PUBLIC_FIELDS = {'id', 'rating', 'comment', 'reviewer_name', 'created_at'}
MY_FIELDS = {'id', 'rating', 'comment', 'approved', 'created_at', 'updated_at'}
ALREADY_WRITTEN = 'You have already written a review.'
ENVELOPE_FIELDS = {'count', 'next', 'previous', 'results'}


def results(response):
    return response.data['results']


def make_student(first_name='Ali', last_name='Khan', **user_kwargs):
    user = baker.make(
        get_user_model(), first_name=first_name, last_name=last_name, **user_kwargs
    )
    student = baker.make(Student, user=user, phone_number='+923001234567')
    return user, student


def make_review(student, rating=5, comment='Great tutor!', approved=True):
    return baker.make(
        Review, student=student, rating=rating, comment=comment, approved=approved
    )


@pytest.fixture
def student_user(authenticate):
    user, student = make_student()
    authenticate(user)
    return user, student


@pytest.fixture
def list_reviews(api_client):
    def do_list_reviews():
        return api_client.get('/reviews/')
    return do_list_reviews


@pytest.fixture
def create_review(api_client):
    def do_create_review(review):
        return api_client.post('/reviews/', review, format='json')
    return do_create_review


@pytest.fixture
def valid_review():
    return {'rating': 5, 'comment': 'Great tutor!'}


@pytest.mark.django_db
class TestListReviews:
    def test_if_user_is_anonymous_returns_200(self, list_reviews):
        response = list_reviews()

        assert response.status_code == status.HTTP_200_OK

    def test_if_user_has_no_student_returns_200(self, list_reviews, authenticate):
        authenticate()

        response = list_reviews()

        assert response.status_code == status.HTTP_200_OK

    def test_if_user_is_student_returns_200(self, list_reviews, student_user):
        response = list_reviews()

        assert response.status_code == status.HTTP_200_OK

    def test_if_no_approved_reviews_returns_empty_page(self, list_reviews):
        _, student = make_student()
        make_review(student, approved=False)

        response = list_reviews()

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {
            'count': 0,
            'next': None,
            'previous': None,
            'results': [],
        }

    def test_if_reviews_are_unapproved_they_are_not_listed(self, list_reviews):
        _, approved_student = make_student()
        _, pending_student = make_student(first_name='Sara', last_name='Ahmed')
        approved = make_review(approved_student, approved=True)
        make_review(pending_student, approved=False)

        response = list_reviews()

        assert [item['id'] for item in results(response)] == [approved.id]

    def test_if_review_is_the_requesters_own_and_unapproved_it_is_not_listed(
        self, list_reviews, student_user
    ):
        _, student = student_user
        make_review(student, approved=False)

        response = list_reviews()

        assert results(response) == []

    def test_if_review_is_listed_returns_exactly_public_fields(self, list_reviews):
        user, student = make_student()
        review = make_review(student, rating=4, comment='Very good')

        response = list_reviews()

        assert len(results(response)) == 1
        item = results(response)[0]
        assert set(item.keys()) == PUBLIC_FIELDS
        assert item['id'] == review.id
        assert item['rating'] == 4
        assert item['comment'] == 'Very good'
        assert item['reviewer_name'] == 'Ali K.'

    def test_if_review_is_listed_no_private_data_is_returned(self, list_reviews):
        user, student = make_student(
            username='secret_username', email='secret@example.com'
        )
        make_review(student)

        response = list_reviews()

        body = response.content.decode()
        assert 'secret_username' not in body
        assert 'secret@example.com' not in body
        assert '+923001234567' not in body
        for key in ('username', 'email', 'phone_number', 'student', 'user'):
            assert key not in results(response)[0]

    @pytest.mark.parametrize(
        'first_name, last_name, expected',
        [
            ('Ali', 'Khan', 'Ali K.'),
            ('Ali', '', 'Ali'),
            ('', 'Khan', 'Student'),
            ('', '', 'Student'),
        ],
    )
    def test_reviewer_name_is_built_from_the_names(
        self, list_reviews, first_name, last_name, expected
    ):
        _, student = make_student(first_name=first_name, last_name=last_name)
        make_review(student)

        response = list_reviews()

        assert results(response)[0]['reviewer_name'] == expected

    def test_if_user_changes_name_reviewer_name_follows(self, list_reviews):
        user, student = make_student()
        make_review(student)
        user.first_name = 'Omar'
        user.last_name = 'Zafar'
        user.save()

        response = list_reviews()

        assert results(response)[0]['reviewer_name'] == 'Omar Z.'

    def test_if_several_reviews_exist_newest_is_first(self, list_reviews):
        now = timezone.now()
        reviews = []
        for days_ago in (3, 1, 2):
            _, student = make_student()
            review = make_review(student)
            Review.objects.filter(pk=review.pk).update(
                created_at=now - timedelta(days=days_ago)
            )
            reviews.append((days_ago, review.id))
        expected = [rid for _, rid in sorted(reviews)]

        response = list_reviews()

        assert [item['id'] for item in results(response)] == expected

    def test_if_created_at_is_equal_highest_id_is_first(self, list_reviews):
        same_time = timezone.now() - timedelta(days=1)
        ids = []
        for _ in range(3):
            _, student = make_student()
            review = make_review(student)
            Review.objects.filter(pk=review.pk).update(created_at=same_time)
            ids.append(review.id)

        response = list_reviews()

        assert [item['id'] for item in results(response)] == sorted(ids, reverse=True)

    def test_if_old_review_is_edited_and_reapproved_it_keeps_its_place(
        self, list_reviews
    ):
        now = timezone.now()
        _, old_student = make_student()
        old_review = make_review(old_student, approved=True)
        Review.objects.filter(pk=old_review.pk).update(
            created_at=now - timedelta(days=3)
        )
        _, new_student = make_student()
        new_review = make_review(new_student, approved=True)
        Review.objects.filter(pk=new_review.pk).update(
            created_at=now - timedelta(days=1)
        )
        # An edit, then an admin re-approval, saves the old review again.
        old_review.refresh_from_db()
        old_review.comment = 'Edited'
        old_review.approved = True
        old_review.save()

        response = list_reviews()

        assert [item['id'] for item in results(response)] == [
            new_review.id,
            old_review.id,
        ]

    def test_if_list_is_returned_it_has_exactly_the_page_envelope(
        self, list_reviews
    ):
        _, student = make_student()
        make_review(student)

        response = list_reviews()

        assert set(response.data.keys()) == ENVELOPE_FIELDS
        assert response.data['count'] == 1
        assert response.data['next'] is None
        assert response.data['previous'] is None


@pytest.mark.django_db
class TestListReviewsPagination:
    def _make_approved(self, total):
        now = timezone.now()
        ids = []
        for index in range(total):
            _, student = make_student()
            review = make_review(student)
            Review.objects.filter(pk=review.pk).update(
                created_at=now - timedelta(minutes=index)
            )
            ids.append(review.id)
        return ids  # newest first

    def test_if_25_reviews_exist_pages_hold_10_10_5(self, api_client):
        self._make_approved(25)

        sizes = [
            len(results(api_client.get('/reviews/', {'page': page})))
            for page in (1, 2, 3)
        ]

        assert sizes == [10, 10, 5]

    def test_if_no_page_is_given_first_page_is_returned(self, api_client):
        ids = self._make_approved(25)

        response = api_client.get('/reviews/')

        assert response.status_code == status.HTTP_200_OK
        assert [item['id'] for item in results(response)] == ids[:10]

    def test_if_pages_are_read_count_is_25_on_every_page(self, api_client):
        self._make_approved(25)

        counts = [
            api_client.get('/reviews/', {'page': page}).data['count']
            for page in (1, 2, 3)
        ]

        assert counts == [25, 25, 25]

    def test_if_pages_are_read_next_and_previous_link_neighbours(
        self, api_client
    ):
        self._make_approved(25)

        page1 = api_client.get('/reviews/', {'page': 1}).data
        page2 = api_client.get('/reviews/', {'page': 2}).data
        page3 = api_client.get('/reviews/', {'page': 3}).data

        assert page1['previous'] is None
        assert 'page=2' in page1['next']
        assert 'page=3' in page2['next']
        assert page2['previous'] is not None
        assert page3['next'] is None
        assert 'page=2' in page3['previous']

    def test_if_pages_are_read_every_review_appears_once_newest_first(
        self, api_client
    ):
        ids = self._make_approved(25)

        seen = []
        for page in (1, 2, 3):
            seen += [
                item['id']
                for item in results(api_client.get('/reviews/', {'page': page}))
            ]

        assert seen == ids

    def test_if_reviews_are_unapproved_they_are_not_counted(self, api_client):
        self._make_approved(12)
        for _ in range(5):
            _, student = make_student()
            make_review(student, approved=False)

        page1 = api_client.get('/reviews/', {'page': 1}).data
        page2 = api_client.get('/reviews/', {'page': 2}).data

        assert page1['count'] == 12
        assert len(page1['results']) == 10
        assert len(page2['results']) == 2

    def test_if_page_is_past_the_end_returns_404(self, api_client):
        self._make_approved(25)

        response = api_client.get('/reviews/', {'page': 4})

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.parametrize('page', ['0', 'abc'])
    def test_if_page_is_invalid_returns_404(self, api_client, page):
        self._make_approved(3)

        response = api_client.get('/reviews/', {'page': page})

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_if_page_size_is_sent_it_is_ignored(self, api_client):
        self._make_approved(25)

        response = api_client.get('/reviews/', {'page_size': 50})

        assert response.status_code == status.HTTP_200_OK
        assert len(results(response)) == 10
        assert response.data['count'] == 25


@pytest.mark.django_db
class TestCreateReview:
    def test_if_user_is_anonymous_returns_401(self, create_review, valid_review):
        response = create_review(valid_review)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_if_user_has_no_student_returns_403(
        self, create_review, authenticate, valid_review
    ):
        authenticate()

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert Review.objects.count() == 0

    def test_if_data_is_valid_returns_201(
        self, create_review, student_user, valid_review
    ):
        _, student = student_user

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_201_CREATED
        review = Review.objects.get()
        assert review.student == student
        assert review.rating == 5
        assert review.comment == 'Great tutor!'
        assert review.approved is False
        assert set(response.data.keys()) == MY_FIELDS
        assert response.data['id'] == review.id
        assert response.data['approved'] is False
        assert response.data['rating'] == 5
        assert response.data['comment'] == 'Great tutor!'

    def test_if_review_is_created_dates_are_utc_iso(
        self, create_review, student_user, valid_review
    ):
        response = create_review(valid_review)

        assert response.data['created_at'].endswith('Z')
        assert response.data['updated_at'].endswith('Z')

    def test_if_student_has_no_booking_returns_201(
        self, create_review, student_user, valid_review
    ):
        response = create_review(valid_review)

        assert response.status_code == status.HTTP_201_CREATED

    def test_if_approved_is_sent_it_is_ignored(self, create_review, student_user):
        response = create_review({'rating': 5, 'comment': 'Nice', 'approved': True})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['approved'] is False
        assert Review.objects.get().approved is False

    def test_if_student_or_user_is_sent_it_is_ignored(
        self, create_review, student_user
    ):
        _, student = student_user
        _, other_student = make_student(first_name='Sara', last_name='Ahmed')

        response = create_review({
            'rating': 5,
            'comment': 'Nice',
            'student': other_student.pk,
            'user': other_student.user.pk,
        })

        assert response.status_code == status.HTTP_201_CREATED
        assert Review.objects.get().student == student

    @pytest.mark.parametrize('rating', [0, 6, -1, 4.5, 'abc', None])
    def test_if_rating_is_invalid_returns_400(
        self, create_review, student_user, rating
    ):
        response = create_review({'rating': rating, 'comment': 'Nice'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'rating' in response.data
        assert Review.objects.count() == 0

    def test_if_rating_is_missing_returns_400(self, create_review, student_user):
        response = create_review({'comment': 'Nice'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'rating' in response.data

    @pytest.mark.parametrize('rating', [1, 2, 3, 4, 5])
    def test_if_rating_is_between_1_and_5_returns_201(
        self, create_review, student_user, rating
    ):
        response = create_review({'rating': rating, 'comment': 'Nice'})

        assert response.status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize('comment', ['', '   ', '\n\t ', 'x' * 1001, None])
    def test_if_comment_is_invalid_returns_400(
        self, create_review, student_user, comment
    ):
        response = create_review({'rating': 5, 'comment': comment})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'comment' in response.data
        assert Review.objects.count() == 0

    def test_if_comment_is_missing_returns_400(self, create_review, student_user):
        response = create_review({'rating': 5})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'comment' in response.data

    def test_if_comment_is_1000_characters_returns_201(
        self, create_review, student_user
    ):
        response = create_review({'rating': 5, 'comment': 'x' * 1000})

        assert response.status_code == status.HTTP_201_CREATED
        assert len(Review.objects.get().comment) == 1000

    def test_if_comment_has_surrounding_whitespace_it_is_trimmed(
        self, create_review, student_user
    ):
        response = create_review({'rating': 5, 'comment': '  Great tutor!  \n'})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['comment'] == 'Great tutor!'
        assert Review.objects.get().comment == 'Great tutor!'

    def test_if_comment_has_inner_line_breaks_they_are_kept(
        self, create_review, student_user
    ):
        response = create_review({'rating': 5, 'comment': 'Line one\nLine two'})

        assert response.status_code == status.HTTP_201_CREATED
        assert Review.objects.get().comment == 'Line one\nLine two'

    def test_if_student_already_has_a_review_returns_400(
        self, create_review, student_user, valid_review
    ):
        _, student = student_user
        first = make_review(student, rating=3, comment='First', approved=False)

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data['non_field_errors'] == [ALREADY_WRITTEN]
        first.refresh_from_db()
        assert first.rating == 3
        assert first.comment == 'First'
        assert Review.objects.count() == 1

    def test_if_first_review_is_approved_second_returns_400(
        self, create_review, student_user, valid_review
    ):
        _, student = student_user
        first = make_review(student, rating=3, comment='First', approved=True)

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data['non_field_errors'] == [ALREADY_WRITTEN]
        first.refresh_from_db()
        assert first.approved is True
        assert first.comment == 'First'

    def test_if_other_student_has_a_review_returns_201(
        self, create_review, student_user, valid_review
    ):
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        make_review(other)

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_201_CREATED
        assert Review.objects.count() == 2

    def test_if_review_is_new_it_is_not_in_public_list_until_approved(
        self, api_client, create_review, student_user, valid_review
    ):
        create_review(valid_review)

        assert results(api_client.get('/reviews/')) == []

        Review.objects.update(approved=True)

        assert len(results(api_client.get('/reviews/'))) == 1


@pytest.mark.django_db
class TestRetrieveMyReview:
    def test_if_user_is_anonymous_returns_401(self, api_client):
        response = api_client.get('/reviews/me/')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_if_user_has_no_student_returns_403(self, api_client, authenticate):
        authenticate()

        response = api_client.get('/reviews/me/')

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.parametrize('approved', [True, False])
    def test_if_student_has_a_review_returns_200(
        self, api_client, student_user, approved
    ):
        _, student = student_user
        review = make_review(student, rating=4, comment='Good', approved=approved)

        response = api_client.get('/reviews/me/')

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data.keys()) == MY_FIELDS
        assert response.data['id'] == review.id
        assert response.data['rating'] == 4
        assert response.data['comment'] == 'Good'
        assert response.data['approved'] is approved

    def test_if_student_has_no_review_returns_404(self, api_client, student_user):
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        make_review(other)

        response = api_client.get('/reviews/me/')

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_if_other_student_has_a_review_it_is_not_returned(
        self, api_client, student_user
    ):
        _, student = student_user
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        make_review(other, comment='Other review')
        mine = make_review(student, comment='My review')

        response = api_client.get('/reviews/me/')

        assert response.data['id'] == mine.id
        assert response.data['comment'] == 'My review'

    def test_if_review_id_route_is_requested_returns_404(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student)

        response = api_client.get(f'/reviews/{review.id}/')

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_if_post_on_me_returns_405(self, api_client, student_user, valid_review):
        response = api_client.post('/reviews/me/', valid_review, format='json')

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


@pytest.mark.django_db
class TestUnsupportedReviewMethods:
    @pytest.mark.parametrize('method', ['put', 'patch', 'delete'])
    def test_if_method_is_not_supported_on_list_returns_405(
        self, api_client, student_user, method
    ):
        response = getattr(api_client, method)('/reviews/', {}, format='json')

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


@pytest.mark.django_db
class TestUpdateMyReview:
    @pytest.mark.parametrize('method', ['put', 'patch'])
    def test_if_user_is_anonymous_returns_401(self, api_client, method):
        response = getattr(api_client, method)(
            '/reviews/me/', {'rating': 5, 'comment': 'Nice'}, format='json'
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.parametrize('method', ['put', 'patch'])
    def test_if_user_has_no_student_returns_403(
        self, api_client, authenticate, method
    ):
        authenticate()

        response = getattr(api_client, method)(
            '/reviews/me/', {'rating': 5, 'comment': 'Nice'}, format='json'
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.parametrize('method', ['put', 'patch'])
    def test_if_student_has_no_review_returns_404(
        self, api_client, student_user, method
    ):
        response = getattr(api_client, method)(
            '/reviews/me/', {'rating': 5, 'comment': 'Nice'}, format='json'
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert Review.objects.count() == 0

    def test_if_rating_is_patched_returns_200(self, api_client, student_user):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)

        response = api_client.patch('/reviews/me/', {'rating': 5}, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['rating'] == 5
        review.refresh_from_db()
        assert review.rating == 5
        assert review.comment == 'Fine'

    def test_if_comment_is_patched_returns_200(self, api_client, student_user):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)

        response = api_client.patch(
            '/reviews/me/', {'comment': 'Much better'}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['comment'] == 'Much better'
        review.refresh_from_db()
        assert review.comment == 'Much better'
        assert review.rating == 3

    def test_if_review_is_edited_created_at_stays_and_updated_at_moves(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)
        long_ago = timezone.now() - timedelta(days=10)
        Review.objects.filter(pk=review.pk).update(
            created_at=long_ago, updated_at=long_ago
        )

        response = api_client.patch('/reviews/me/', {'rating': 4}, format='json')

        assert response.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.created_at == long_ago
        assert review.updated_at > long_ago

    def test_if_put_is_valid_returns_200(self, api_client, student_user):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)

        response = api_client.put(
            '/reviews/me/', {'rating': 4, 'comment': 'Updated'}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data.keys()) == MY_FIELDS
        review.refresh_from_db()
        assert review.rating == 4
        assert review.comment == 'Updated'

    @pytest.mark.parametrize(
        'payload',
        [{'rating': 4}, {'comment': 'Changed comment'}],
    )
    def test_if_rating_or_comment_changes_approval_is_reset(
        self, api_client, student_user, payload
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=True)

        response = api_client.patch('/reviews/me/', payload, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['approved'] is False
        review.refresh_from_db()
        assert review.approved is False
        assert results(api_client.get('/reviews/')) == []

    def test_if_put_changes_values_approval_is_reset(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=True)

        response = api_client.put(
            '/reviews/me/', {'rating': 3, 'comment': 'Different'}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.approved is False

    def test_if_put_has_same_values_approval_is_kept(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=True)

        response = api_client.put(
            '/reviews/me/', {'rating': 3, 'comment': 'Fine'}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['approved'] is True
        review.refresh_from_db()
        assert review.approved is True
        assert len(results(api_client.get('/reviews/'))) == 1

    def test_if_patch_has_same_values_approval_is_kept(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=True)

        response = api_client.patch(
            '/reviews/me/', {'rating': 3, 'comment': 'Fine'}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.approved is True

    def test_if_approved_is_sent_it_is_ignored(self, api_client, student_user):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)

        response = api_client.patch(
            '/reviews/me/', {'comment': 'New text', 'approved': True}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['approved'] is False
        review.refresh_from_db()
        assert review.approved is False

    def test_if_approved_true_is_sent_with_same_values_it_is_ignored(
        self, api_client, student_user
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine', approved=False)

        api_client.put(
            '/reviews/me/',
            {'rating': 3, 'comment': 'Fine', 'approved': True},
            format='json',
        )

        review.refresh_from_db()
        assert review.approved is False

    @pytest.mark.parametrize('rating', [0, 6, -1, 4.5, 'abc'])
    def test_if_rating_is_invalid_returns_400(
        self, api_client, student_user, rating
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine')

        response = api_client.patch('/reviews/me/', {'rating': rating}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'rating' in response.data
        review.refresh_from_db()
        assert review.rating == 3

    @pytest.mark.parametrize('comment', ['', '   ', 'x' * 1001])
    def test_if_comment_is_invalid_returns_400(
        self, api_client, student_user, comment
    ):
        _, student = student_user
        review = make_review(student, rating=3, comment='Fine')

        response = api_client.patch(
            '/reviews/me/', {'comment': comment}, format='json'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'comment' in response.data
        review.refresh_from_db()
        assert review.comment == 'Fine'

    def test_if_put_is_missing_fields_returns_400(self, api_client, student_user):
        _, student = student_user
        make_review(student)

        response = api_client.put('/reviews/me/', {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'rating' in response.data
        assert 'comment' in response.data

    def test_if_other_student_has_a_review_it_is_not_changed(
        self, api_client, student_user
    ):
        _, student = student_user
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        other_review = make_review(other, rating=2, comment='Other', approved=True)
        make_review(student, rating=3, comment='Mine')

        api_client.patch('/reviews/me/', {'rating': 5, 'comment': 'Edited'}, format='json')

        other_review.refresh_from_db()
        assert other_review.rating == 2
        assert other_review.comment == 'Other'
        assert other_review.approved is True


@pytest.mark.django_db
class TestDeleteMyReview:
    def test_if_user_is_anonymous_returns_401(self, api_client):
        response = api_client.delete('/reviews/me/')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_if_user_has_no_student_returns_403(self, api_client, authenticate):
        authenticate()

        response = api_client.delete('/reviews/me/')

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_if_student_has_a_review_returns_204(self, api_client, student_user):
        _, student = student_user
        make_review(student)

        response = api_client.delete('/reviews/me/')

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Review.objects.filter(student=student).exists()

    def test_if_other_student_has_a_review_only_own_is_deleted(
        self, api_client, student_user
    ):
        _, student = student_user
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        other_review = make_review(other)
        make_review(student)

        api_client.delete('/reviews/me/')

        assert Review.objects.filter(pk=other_review.pk).exists()
        assert Review.objects.count() == 1

    def test_if_review_is_deleted_me_returns_404(self, api_client, student_user):
        _, student = student_user
        make_review(student)
        api_client.delete('/reviews/me/')

        response = api_client.get('/reviews/me/')

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_if_review_is_deleted_student_can_write_a_new_one(
        self, api_client, create_review, student_user, valid_review
    ):
        _, student = student_user
        old = make_review(student)
        api_client.delete('/reviews/me/')

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['id'] != old.id
        assert Review.objects.filter(student=student).count() == 1

    def test_if_review_is_rewritten_after_delete_created_at_is_new(
        self, api_client, create_review, student_user, valid_review
    ):
        _, student = student_user
        old = make_review(student)
        old_created_at = timezone.now() - timedelta(days=5)
        Review.objects.filter(pk=old.pk).update(created_at=old_created_at)
        api_client.delete('/reviews/me/')

        response = create_review(valid_review)

        assert response.status_code == status.HTTP_201_CREATED
        assert Review.objects.get(pk=response.data['id']).created_at > old_created_at

    def test_if_student_has_no_review_returns_404(self, api_client, student_user):
        _, other = make_student(first_name='Sara', last_name='Ahmed')
        make_review(other)

        response = api_client.delete('/reviews/me/')

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert Review.objects.count() == 1


@pytest.mark.django_db
class TestReviewCascade:
    def test_if_user_is_deleted_student_and_review_are_deleted(self):
        user, student = make_student()
        make_review(student)

        user.delete()

        assert not Student.objects.filter(pk=student.pk).exists()
        assert Review.objects.count() == 0

    def test_if_student_is_deleted_review_is_deleted(self):
        _, student = make_student()
        make_review(student)

        student.delete()

        assert Review.objects.count() == 0
