"""
YouTube Publisher

Handles OAuth2 authentication and video upload to YouTube
using the YouTube Data API v3.
"""

import pickle
from pathlib import Path
from datetime import datetime
from typing import Optional

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

from ..utils.logging import get_logger
from ..utils.models import VideoProject, YouTubeMetadata

logger = get_logger(__name__)

# YouTube API scopes
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class YouTubePublisher:
    """
    Publishes videos to YouTube using the Data API v3.

    Handles OAuth2 authentication, video upload, and metadata setting.
    Supports resumable uploads for large files.
    """

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        credentials_path: Optional[Path] = None,
        token_path: Optional[Path] = None,
    ):
        """
        Initialize the YouTube publisher.

        Either provide client_id/client_secret or credentials_path
        pointing to a client_secrets.json file.

        Args:
            client_id: OAuth2 client ID
            client_secret: OAuth2 client secret
            credentials_path: Path to client_secrets.json
            token_path: Path to store OAuth2 token
        """
        self.client_id = client_id
        self.client_secret = client_secret
        self.credentials_path = credentials_path
        self.token_path = token_path or Path("./config/youtube_token.pickle")

        self._youtube = None
        self._credentials = None

    def authenticate(self):
        """
        Authenticate with YouTube API.

        Will open a browser for OAuth2 consent if no valid token exists.
        """
        logger.info("Authenticating with YouTube API...")

        # Try to load existing token
        if self.token_path and self.token_path.exists():
            with open(self.token_path, "rb") as token:
                self._credentials = pickle.load(token)

        # Check if credentials are valid
        if self._credentials and self._credentials.expired and self._credentials.refresh_token:
            logger.info("Refreshing expired token...")
            self._credentials.refresh(Request())
        elif not self._credentials or not self._credentials.valid:
            logger.info("No valid credentials, starting OAuth2 flow...")

            if self.credentials_path and self.credentials_path.exists():
                # Use client_secrets.json file
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_path),
                    SCOPES,
                )
            elif self.client_id and self.client_secret:
                # Build config from parameters
                client_config = {
                    "installed": {
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "redirect_uris": ["urn:ietf:wg:oauth:2.0:oob", "http://localhost"],
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                    }
                }
                flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            else:
                raise ValueError(
                    "No credentials provided. Set client_id/client_secret or credentials_path."
                )

            self._credentials = flow.run_local_server(port=0)

        # Save credentials for next time
        if self.token_path:
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.token_path, "wb") as token:
                pickle.dump(self._credentials, token)

        # Build YouTube API client
        self._youtube = build("youtube", "v3", credentials=self._credentials)
        logger.info("YouTube authentication successful")

    @property
    def youtube(self):
        """Get authenticated YouTube API client."""
        if self._youtube is None:
            self.authenticate()
        return self._youtube

    async def upload_video(
        self,
        video_project: VideoProject,
        metadata: YouTubeMetadata,
        notify_subscribers: bool = False,
    ) -> YouTubeMetadata:
        """
        Upload a video to YouTube.

        Uses resumable upload for large files.

        Args:
            video_project: Video project with file path
            metadata: YouTube metadata for the video
            notify_subscribers: Whether to notify channel subscribers

        Returns:
            Updated YouTubeMetadata with video ID and URL
        """
        logger.info(f"Uploading video: {metadata.title}")
        logger.info(f"File: {video_project.output_path}")
        logger.info(f"Size: {video_project.file_size_bytes / 1024 / 1024:.1f} MB")

        # Prepare video metadata
        body = {
            "snippet": {
                "title": metadata.title,
                "description": metadata.description,
                "tags": metadata.tags,
                "categoryId": str(metadata.category_id),
                "defaultLanguage": metadata.default_language,
            },
            "status": {
                "privacyStatus": metadata.privacy_status,
                "selfDeclaredMadeForKids": metadata.made_for_kids,
            },
        }

        # Create media upload
        media = MediaFileUpload(
            str(video_project.output_path),
            mimetype="video/mp4",
            resumable=True,
            chunksize=10 * 1024 * 1024,  # 10MB chunks
        )

        # Create upload request
        request = self.youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
            notifySubscribers=notify_subscribers,
        )

        # Execute with progress tracking
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                progress = int(status.progress() * 100)
                logger.info(f"Upload progress: {progress}%")

        video_id = response["id"]
        video_url = f"https://www.youtube.com/watch?v={video_id}"

        logger.info(f"Upload complete! Video ID: {video_id}")
        logger.info(f"Video URL: {video_url}")

        # Update metadata with results
        metadata.video_id = video_id
        metadata.video_url = video_url
        metadata.uploaded_at = datetime.utcnow()

        return metadata

    async def upload_thumbnail(
        self,
        video_id: str,
        thumbnail_path: Path,
    ) -> bool:
        """
        Upload a custom thumbnail for a video.

        Requires the video to be yours and channel to have
        custom thumbnails enabled.

        Args:
            video_id: YouTube video ID
            thumbnail_path: Path to thumbnail image

        Returns:
            True if successful
        """
        logger.info(f"Uploading thumbnail for video: {video_id}")

        media = MediaFileUpload(str(thumbnail_path), mimetype="image/png")

        try:
            self.youtube.thumbnails().set(
                videoId=video_id,
                media_body=media,
            ).execute()

            logger.info("Thumbnail uploaded successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to upload thumbnail: {e}")
            return False

    async def update_video_metadata(
        self,
        video_id: str,
        metadata: YouTubeMetadata,
    ) -> bool:
        """
        Update metadata for an existing video.

        Args:
            video_id: YouTube video ID
            metadata: Updated metadata

        Returns:
            True if successful
        """
        logger.info(f"Updating metadata for video: {video_id}")

        body = {
            "id": video_id,
            "snippet": {
                "title": metadata.title,
                "description": metadata.description,
                "tags": metadata.tags,
                "categoryId": str(metadata.category_id),
            },
        }

        try:
            self.youtube.videos().update(
                part="snippet",
                body=body,
            ).execute()

            logger.info("Metadata updated successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to update metadata: {e}")
            return False

    async def get_video_status(self, video_id: str) -> dict:
        """
        Get the current status of a video.

        Args:
            video_id: YouTube video ID

        Returns:
            Dict with video status information
        """
        response = self.youtube.videos().list(
            part="status,processingDetails",
            id=video_id,
        ).execute()

        if not response.get("items"):
            raise ValueError(f"Video not found: {video_id}")

        item = response["items"][0]

        return {
            "video_id": video_id,
            "privacy_status": item.get("status", {}).get("privacyStatus"),
            "upload_status": item.get("status", {}).get("uploadStatus"),
            "processing_status": item.get("processingDetails", {}).get("processingStatus"),
            "processing_progress": item.get("processingDetails", {}).get(
                "processingProgress", {}
            ).get("partsProcessed"),
        }

    def check_quota(self) -> dict:
        """
        Check remaining API quota.

        Note: This is approximate as YouTube doesn't provide
        exact quota information via API.

        Returns:
            Dict with quota information
        """
        # YouTube API doesn't directly expose quota info
        # We can only track our own usage
        return {
            "note": "YouTube API quota information not directly available",
            "daily_limit": 10000,  # Standard quota
            "cost_per_upload": 1600,  # Videos.insert cost
            "estimated_uploads_remaining": 6,  # Approximate
        }


class MockYouTubePublisher(YouTubePublisher):
    """
    Mock publisher for testing without actual YouTube uploads.
    """

    def __init__(self):
        super().__init__()
        self._upload_count = 0

    def authenticate(self):
        logger.info("Mock authentication - no actual auth performed")

    async def upload_video(
        self,
        video_project: VideoProject,
        metadata: YouTubeMetadata,
        notify_subscribers: bool = False,
    ) -> YouTubeMetadata:
        """Simulate video upload."""
        self._upload_count += 1
        mock_video_id = f"MOCK_{self._upload_count:05d}"

        logger.info(f"[MOCK] Uploading video: {metadata.title}")
        logger.info(f"[MOCK] File: {video_project.output_path}")
        logger.info(f"[MOCK] Generated video ID: {mock_video_id}")

        metadata.video_id = mock_video_id
        metadata.video_url = f"https://www.youtube.com/watch?v={mock_video_id}"
        metadata.uploaded_at = datetime.utcnow()

        return metadata

    async def upload_thumbnail(
        self,
        video_id: str,
        thumbnail_path: Path,
    ) -> bool:
        logger.info(f"[MOCK] Uploading thumbnail for: {video_id}")
        return True
