# Amano Assurance

Static HTML, CSS, and JavaScript website with a Vercel Python Serverless
Function for the Meta WhatsApp Cloud API webhook. The function uses no
database, stores no conversation history, and processes webhook data in memory.

## Project layout and routing

- `index.html`, `style.css`, `script.js`, and `image/` are the existing static
  website.
- `api/whatsapp.py` serves the webhook at `/api/whatsapp`.
- The function uses only the Python standard library. No `requirements.txt`,
  database, or `vercel.json` is needed for this file-based Vercel function.

Vercel maps Python files in `api/` to their corresponding `/api/` routes. Keep
the current Vercel project, domain, and repository root. No frontend WhatsApp
links or contact numbers need to change.

## Meta setup

1. Sign in to [Meta for Developers](https://developers.facebook.com/) and
   create an app using the WhatsApp business messaging use case. Associate it
   with the correct Meta business portfolio.
2. In the app's WhatsApp API Setup, create or connect a WhatsApp Business
   Account (WABA). Add and verify the business phone number that should receive
   website enquiries. Use the same business number the existing WhatsApp links
   open; this project does not change those links.
3. From WhatsApp API Setup, copy the **Phone Number ID**. Generate a production
   access token for a system user assigned to the app and WABA, with the
   `whatsapp_business_messaging` permission. A temporary token is suitable only
   for initial testing.
4. Find the **App Secret** in the Meta app settings. Create a separate,
   unpredictable verification token for `WHATSAPP_VERIFY_TOKEN`; it is a value you
   choose, not a Meta-issued credential.
5. Keep the token, phone number ID, app secret, and verification token private.
   Do not put credentials in the website or commit them to the repository.

Meta may require business/account setup, phone verification, a payment method,
or additional review before production messaging is available. Follow the
current requirements shown in your Meta app.

## Configure the existing Vercel project

1. Open the existing project in Vercel. Keep its current Git repository, root
   directory, and domain; do not create a second project.
2. Confirm the project can use file-based Python functions. If Vercel requires
   a framework choice, use `Other` rather than a conflicting framework preset.
   Preserve the existing static output settings and do not add a build command
   that bypasses Vercel's normal static-file and `api/` detection.
3. In **Settings → Environment Variables**, add these server-side variables
   for the environments where the function will run:

   | Name | Value |
   | --- | --- |
   | `WHATSAPP_TOKEN` | WhatsApp Cloud API access token |
   | `WHATSAPP_PHONE_NUMBER_ID` | Numeric WhatsApp Cloud API Phone Number ID |
   | `WHATSAPP_VERIFY_TOKEN` | The private verification token you created |
   | `WHATSAPP_APP_SECRET` | Meta app secret |
   | `GRAPH_API_VERSION` | A supported Graph API version, formatted `vX.Y` |

   Do not prefix these with `NEXT_PUBLIC_` or expose them to the browser. The
   function requires all five values and does not provide hardcoded defaults.
   For backward compatibility, it also accepts the previous names
   `PHONE_NUMBER_ID`, `VERIFY_TOKEN`, and `META_APP_SECRET` when the corresponding
   `WHATSAPP_` variable is unset or empty. Prefer the names in the table for new
   Vercel configuration.
4. Deploy the changes through the existing Vercel Git integration or, from a
   CLI already linked to this project, run:

   ```shell
   vercel --prod
   ```

   The production webhook URL is
   `https://YOUR-VERCEL-DOMAIN/api/whatsapp`. Deploying from this repository
   does not require a separate backend host.

## Register and verify the webhook in Meta

1. In the Meta app's WhatsApp **Configuration** (or the WhatsApp configuration
   for the app's use case), enter the deployed HTTPS webhook URL and the exact
   same `WHATSAPP_VERIFY_TOKEN` value configured in Vercel.
2. Save/verify the callback. Meta sends a GET challenge; the function checks
   `hub.mode` and the verification token, then returns `hub.challenge`.
3. Subscribe the app to the WhatsApp `messages` webhook field. The POST handler
   authenticates the raw request body using `WHATSAPP_APP_SECRET` and
   `X-Hub-Signature-256`.
4. Confirm the app is connected to the WABA and that the access token has
   `whatsapp_business_messaging`. Use Meta's test recipient flow if the
   business number is not yet ready for production.

## Test the conversation

1. Send `Hi` to the connected business number. Opening a website link alone
   does not trigger a reply; the customer must send a WhatsApp message.
2. The function should send `Welcome to Amano Assurance! Please select your
   insurance requirement.` with three reply buttons: Health Insurance, Life
   Insurance, and Motor Insurance.
3. Select each button in turn and confirm the matching acknowledgement:
   `Thank you for your interest in <category>. Our customer care team will
   contact you shortly.`
4. Send `menu` (in any letter case) to show the three options again.
5. Confirm delivery/read-status webhooks do not start a conversation. Check
   Vercel Function logs for generic errors only; the function does not log
   incoming payloads, phone numbers, tokens, or API response bodies.

The function makes a time-limited Cloud API request for each reply. It returns
an error status if message delivery fails so Meta can retry. There is no
persistent idempotency store, so retries can result in duplicate replies;
duplicate prevention is not guaranteed in this stateless design. Any
non-button incoming customer message starts the menu again because the
function does not retain conversation state.

## Local development

Python 3.12 or newer is supported by Vercel's Python runtime. There are no
Python packages to install. To run locally with Vercel's routing, install the
Vercel CLI and run `vercel dev` from the repository root:

```shell
npm install --global vercel
vercel dev
```

Set the five environment variables in the local environment before testing.
Never use production credentials in browser code or commit them to Git.
