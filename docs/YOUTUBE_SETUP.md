# YouTube API Setup Guide

This guide walks you through setting up YouTube Data API v3 for automated video uploads.

## Step 1: Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Click **Select a project** → **New Project**
3. Name it: `EON DeepLearn`
4. Click **Create**

## Step 2: Enable YouTube Data API

1. In your project, go to **APIs & Services** → **Library**
2. Search for **YouTube Data API v3**
3. Click on it → Click **Enable**

## Step 3: Create OAuth 2.0 Credentials

1. Go to **APIs & Services** → **Credentials**
2. Click **+ CREATE CREDENTIALS** → **OAuth client ID**
3. If prompted, configure the **OAuth consent screen**:
   - User Type: **External** (or Internal if using Google Workspace)
   - App name: `EON DeepLearn`
   - User support email: Your email
   - Developer contact: Your email
   - Click **Save and Continue** through the remaining steps

4. Back in Credentials, click **+ CREATE CREDENTIALS** → **OAuth client ID**
5. Application type: **Desktop app**
6. Name: `EON DeepLearn Desktop`
7. Click **Create**

## Step 4: Download Credentials

1. In the OAuth 2.0 Client IDs list, find your client
2. Click the **Download** icon (⬇️)
3. Save as `client_secrets.json`
4. Place it in your project's `config/` folder

## Step 5: First-Time Authentication

The first time you run the publisher, it will open a browser for OAuth consent:

```python
from src.publishing import YouTubePublisher

publisher = YouTubePublisher(
    credentials_path="./config/client_secrets.json"
)

# This opens browser for consent
publisher.authenticate()

# After consent, a token is saved to config/youtube_token.pickle
# Future runs won't need browser authentication
```

## Step 6: Add Test Users (Important!)

While your app is in "Testing" mode:

1. Go to **APIs & Services** → **OAuth consent screen**
2. Under **Test users**, click **+ ADD USERS**
3. Add the Google account email you'll use for the YouTube channel
4. Only these accounts can authorize the app

## Step 7: Replit Configuration

In Replit Secrets, add:
- `YOUTUBE_CLIENT_ID` = (from client_secrets.json)
- `YOUTUBE_CLIENT_SECRET` = (from client_secrets.json)

Or upload `client_secrets.json` directly to your Replit project.

## API Quotas

YouTube API has daily quotas:

| Action | Cost (units) |
|--------|-------------|
| videos.insert (upload) | 1,600 |
| thumbnails.set | 50 |
| videos.update | 50 |

**Default quota: 10,000 units/day = ~6 video uploads**

### Request Quota Increase

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Navigate to **APIs & Services** → **YouTube Data API v3** → **Quotas**
3. Click **Edit Quotas** or **Request Increase**
4. Fill out the form explaining your use case

## Troubleshooting

### "Access blocked: This app's request is invalid"
- Make sure you've added your email as a test user
- Check that OAuth consent screen is configured

### "Quota exceeded"
- Wait 24 hours for quota reset
- Request quota increase for production

### "Invalid client secrets"
- Re-download client_secrets.json
- Make sure it's the Desktop app type, not Web app

## Production Checklist

Before going to production:

1. [ ] Submit app for verification (to remove "Testing" limitation)
2. [ ] Request quota increase (for more than 6 uploads/day)
3. [ ] Set up a dedicated YouTube channel for EON DeepLearn
4. [ ] Configure channel branding, description, etc.
