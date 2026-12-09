**Prerequisites:**

1. Find your Bing Ads Account ID and Customer ID. Follow [this part of the official documentation](https://learn.microsoft.com/en-us/advertising/guides/get-started?view=bingads-13#get-ids). Both should be numbers such as `391827251`.

2. Log into your account using the Authorize Account button in the Keboola interface. 

**Signing in with a Google account (optional):**

The Authorize Account button signs in with a Microsoft account only. If your Microsoft Advertising user signs in with
Google, fill in the **Google sign-in** section instead; it takes precedence over the Authorize Account button.

1. In [Google Cloud](https://console.cloud.google.com/apis/credentials), create an OAuth client of type *Web
   application* with the authorized redirect URI `https://developers.google.com/oauthplayground`. Publish the OAuth
   consent screen (In production): in Testing mode Google expires the refresh token after 7 days.
2. Open the [OAuth 2.0 Playground](https://developers.google.com/oauthplayground), click the gear icon, check *Use
   your own OAuth credentials* and enter the client ID and secret.
3. In *Step 1* enter the scopes `openid email profile`, click *Authorize APIs* and sign in with the Google account
   you use for Microsoft Advertising.
4. In *Step 2* click *Exchange authorization code for tokens* and copy the refresh token.
5. Enter the client ID, client secret and refresh token in the Google sign-in section.
