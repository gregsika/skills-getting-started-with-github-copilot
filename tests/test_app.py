from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

import pytest
from fastapi.testclient import TestClient

from src.app import activities, app


@pytest.fixture(autouse=True)
def restore_activities():
    original_activities = deepcopy(activities)
    yield
    activities.clear()
    activities.update(original_activities)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_root_redirects_to_static_index(client):
    # Arrange

    # Act
    response = client.get("/", follow_redirects=False)

    # Assert
    assert response.status_code == 307
    assert response.headers["location"] == "/static/index.html"


def test_get_activities_returns_activity_data(client):
    # Arrange

    # Act
    response = client.get("/activities")

    # Assert
    assert response.status_code == 200
    assert "Chess Club" in response.json()
    assert response.json()["Chess Club"]["participants"] == [
        "michael@mergington.edu",
        "daniel@mergington.edu",
    ]


def test_signup_for_activity_succeeds(client):
    # Arrange
    email = "new.student@mergington.edu"

    # Act
    response = client.post(
        "/activities/Chess%20Club/signup",
        params={"email": email},
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "message": f"Signed up {email} for Chess Club",
    }
    assert email in activities["Chess Club"]["participants"]


def test_signup_for_unknown_activity_returns_not_found(client):
    # Arrange

    # Act
    response = client.post(
        "/activities/Unknown%20Club/signup",
        params={"email": "student@mergington.edu"},
    )

    # Assert
    assert response.status_code == 404
    assert response.json() == {"detail": "Activity not found"}


def test_signup_for_duplicate_participant_returns_bad_request(client):
    # Arrange
    email = "michael@mergington.edu"

    # Act
    response = client.post(
        "/activities/Chess%20Club/signup",
        params={"email": email},
    )

    # Assert
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Student already signed up for this activity",
    }


def test_signup_for_full_activity_returns_bad_request(client):
    # Arrange
    activity = activities["Chess Club"]
    activity["participants"] = [
        f"student{i}@mergington.edu"
        for i in range(activity["max_participants"])
    ]

    # Act
    response = client.post(
        "/activities/Chess%20Club/signup",
        params={"email": "new.student@mergington.edu"},
    )

    # Assert
    assert response.status_code == 400
    assert response.json() == {"detail": "Activity is full"}


def test_concurrent_signups_do_not_exceed_capacity(client):
    # Arrange
    activity = activities["Chess Club"]

    class SlowLengthList(list):
        def __len__(self):
            sleep(0.05)
            return super().__len__()

    activity["participants"] = SlowLengthList(
        f"student{i}@mergington.edu"
        for i in range(activity["max_participants"] - 1)
    )
    emails = [
        f"concurrent{i}@mergington.edu"
        for i in range(10)
    ]
    request_barrier = Barrier(len(emails))

    def signup(email):
        request_barrier.wait()
        return client.post(
            "/activities/Chess%20Club/signup",
            params={"email": email},
        )

    # Act
    with ThreadPoolExecutor(max_workers=10) as executor:
        responses = list(executor.map(signup, emails))

    # Assert
    assert sum(response.status_code == 200 for response in responses) == 1
    assert len(activity["participants"]) == activity["max_participants"]


def test_unregister_from_activity_succeeds(client):
    # Arrange
    email = "michael@mergington.edu"

    # Act
    response = client.delete(
        "/activities/Chess%20Club/unregister",
        params={"email": email},
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "message": f"Unregistered {email} from Chess Club",
    }
    assert email not in activities["Chess Club"]["participants"]


def test_unregister_from_unknown_activity_returns_not_found(client):
    # Arrange

    # Act
    response = client.delete(
        "/activities/Unknown%20Club/unregister",
        params={"email": "student@mergington.edu"},
    )

    # Assert
    assert response.status_code == 404
    assert response.json() == {"detail": "Activity not found"}


def test_unregister_missing_participant_returns_not_found(client):
    # Arrange
    email = "missing@mergington.edu"

    # Act
    response = client.delete(
        "/activities/Chess%20Club/unregister",
        params={"email": email},
    )

    # Assert
    assert response.status_code == 404
    assert response.json() == {"detail": "Participant not found"}
