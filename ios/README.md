# Market Lab for iPhone

The optional SwiftUI app loads the [published dashboard](https://noahlindblade1.github.io/BOT/docs/) over HTTPS. It needs a connection and picks up site updates without an app rebuild. It uses the existing dashboard controls and adds native [impact feedback](https://developer.apple.com/documentation/uikit/uiimpactfeedbackgenerator). It does not start the local paper engine or connect to an exchange account.

## Run on a phone

1. Open `MarketLab.xcodeproj` in Xcode 16 or newer on a Mac. Choose the MarketLab target under **Signing & Capabilities** and select a development team. Change the bundle ID if Xcode reports a conflict.
2. Connect an iPhone with iOS 16 or newer. Select it as the run destination, follow Xcode’s pairing prompts, then choose **Product → Run**.
3. Open **Display and feedback** in the dashboard. Select **Strong** and tap **Test haptics**. Compare **Light** and **Off**. The phone and system settings determine the physical response. A regular browser does not install this bridge.

## Verification

The project uses Apple frameworks only. To check compilation on a Mac from this folder, run the following command.

```sh
xcodebuild -project MarketLab.xcodeproj -target MarketLab -configuration Debug -sdk iphonesimulator CODE_SIGNING_ALLOWED=NO build
```

Test VoiceOver navigation, light and dark appearance, Reduce Motion, pull to refresh, source links, file export and retry after network loss. Use a physical phone for haptics. The source and project structure were parsed on Linux. Building, signing, running WebKit and feeling the impacts still require Apple hardware and tools.

## Scope

The [WebKit message handler](https://developer.apple.com/documentation/webkit/wkscriptmessagehandler) accepts only `light` and `heavy` on `marketHaptic` from the main dashboard document in the active app. It checks the origin and exact document path and rate-limits impacts. Selected HTTPS sources open outside the dashboard when tapped. Blob exports use temporary local files and the iOS share sheet. The deployed web content is trusted, so load only data appropriate for that site. No private keys, signing identities or background jobs are included.
