import CoreHaptics
import SwiftUI
import UIKit
import WebKit

@main
struct MarketLab: App {
    var body: some Scene {
        WindowGroup { Dashboard() }
    }
}

private enum Site {
    static let home = URL(string: "https://noahlindblade1.github.io/BOT/docs/")!
    static let haptic = "marketHaptic"
    static let references: Set<String> = [
        "www.sec.gov", "gibs.earthdata.nasa.gov", "github.com", "polymarket.com", "rareui.com", "magicui.design"
    ]

    static func trusted(_ url: URL?) -> Bool {
        guard let url, let parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else {
            return false
        }
        return parts.scheme == "https" && parts.host == home.host &&
            parts.user == nil && parts.password == nil &&
            (parts.port == nil || parts.port == 443) &&
            ["/BOT/docs/", "/BOT/docs/index.html"].contains(parts.percentEncodedPath)
    }
}

private struct Export: Identifiable {
    let id = UUID()
    let url: URL
}

private struct ShareSheet: UIViewControllerRepresentable {
    let file: URL
    func makeUIViewController(context: Context) -> UIActivityViewController {
        let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        sheet.completionWithItemsHandler = { _, _, _, _ in
            try? FileManager.default.removeItem(at: file)
        }
        return sheet
    }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

private struct Dashboard: View {
    @State private var failure = false
    @State private var file: Export?
    @State private var loading = true

    var body: some View {
        ZStack {
            if failure {
                VStack(spacing: 16) {
                    Image(systemName: "network.slash").font(.largeTitle).accessibilityHidden(true)
                    Text("Market Lab couldn’t load").font(.headline)
                    Text("Check your internet connection and try again.").multilineTextAlignment(.center)
                    Button("Try again") {
                        loading = true
                        failure = false
                    }.buttonStyle(.borderedProminent)
                }.padding()
            } else {
                Browser(failed: $failure, loading: $loading, file: $file)
                if loading {
                    ProgressView("Loading Market Lab").padding()
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18))
                }
            }
        }
        .sheet(item: $file) { ShareSheet(file: $0.url) }
    }
}

private struct Browser: UIViewRepresentable {
    @Binding var failed: Bool
    @Binding var loading: Bool
    @Binding var file: Export?

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = false
        if CHHapticEngine.capabilitiesForHardware().supportsHaptics {
            configuration.userContentController.add(context.coordinator, name: Site.haptic)
        }
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.allowsLinkPreview = false
        view.scrollView.contentInsetAdjustmentBehavior = .never
        let refresh = UIRefreshControl()
        refresh.accessibilityLabel = "Refresh research"
        refresh.addTarget(context.coordinator, action: #selector(Coordinator.refresh), for: .valueChanged)
        view.scrollView.refreshControl = refresh
        context.coordinator.browser = view
        view.load(URLRequest(url: Site.home))
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {}

    static func dismantleUIView(_ view: WKWebView, coordinator: Coordinator) {
        view.navigationDelegate = nil
        view.configuration.userContentController.removeScriptMessageHandler(forName: Site.haptic)
        view.stopLoading()
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler, WKDownloadDelegate {
        private var owner: Browser
        weak var browser: WKWebView?
        private var lastImpact: TimeInterval = -.infinity
        private var heavy: UIImpactFeedbackGenerator?
        private var light: UIImpactFeedbackGenerator?
        private var downloads: [ObjectIdentifier: URL] = [:]

        init(_ owner: Browser) { self.owner = owner }

        @objc func refresh() {
            browser?.reloadFromOrigin()
        }

        func userContentController(_ userContentController: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            let frame = message.frameInfo
            let origin = frame.securityOrigin
            guard let web = browser, web === message.webView,
                  web.window?.windowScene?.activationState == .foregroundActive,
                  message.name == Site.haptic, frame.isMainFrame,
                  origin.protocol == "https", origin.host == Site.home.host,
                  origin.port == 0 || origin.port == 443,
                  Site.trusted(frame.request.url), Site.trusted(web.url),
                  let command = message.body as? String,
                  command == "heavy" || command == "light" else { return }

            let now = ProcessInfo.processInfo.systemUptime
            guard now - lastImpact >= 0.14 else { return }
            lastImpact = now
            if heavy == nil || light == nil {
                if #available(iOS 17.5, *) {
                    heavy = UIImpactFeedbackGenerator(style: .heavy, view: web)
                    light = UIImpactFeedbackGenerator(style: .light, view: web)
                } else {
                    heavy = UIImpactFeedbackGenerator(style: .heavy)
                    light = UIImpactFeedbackGenerator(style: .light)
                }
            }
            (command == "heavy" ? heavy : light)?.impactOccurred()
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { decisionHandler(.cancel); return }
            if action.targetFrame?.isMainFrame == true && Site.trusted(url) {
                decisionHandler(.allow)
                return
            }
            let fromDesk = action.sourceFrame.isMainFrame && Site.trusted(webView.url) &&
                Site.trusted(action.sourceFrame.request.url)
            if fromDesk && action.shouldPerformDownload &&
                url.absoluteString.hasPrefix("blob:https://noahlindblade1.github.io/") {
                decisionHandler(.download)
                return
            }
            decisionHandler(.cancel)
            if fromDesk && action.navigationType == .linkActivated && url.scheme == "https" &&
                url.user == nil && url.password == nil && url.port == nil &&
                Site.references.contains(url.host ?? "") {
                UIApplication.shared.open(url)
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                     decisionHandler: @escaping @MainActor @Sendable (WKNavigationResponsePolicy) -> Void) {
            guard response.isForMainFrame, Site.trusted(response.response.url),
                  let http = response.response as? HTTPURLResponse,
                  (200..<300).contains(http.statusCode), http.mimeType == "text/html" else {
                decisionHandler(.cancel)
                if response.isForMainFrame { owner.failed = true }
                return
            }
            decisionHandler(.allow)
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            webView.scrollView.refreshControl?.endRefreshing()
            owner.loading = false
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            if (error as NSError).code != NSURLErrorCancelled { owner.failed = true }
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                     withError error: Error) {
            if (error as NSError).code != NSURLErrorCancelled { owner.failed = true }
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { owner.failed = true }

        func webView(_ webView: WKWebView, navigationAction: WKNavigationAction,
                     didBecome download: WKDownload) {
            download.delegate = self
        }

        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                      suggestedFilename: String, completionHandler: @escaping @MainActor @Sendable (URL?) -> Void) {
            let suffix = (suggestedFilename as NSString).pathExtension.lowercased()
            guard ["json", "csv"].contains(suffix), downloads.isEmpty,
                  Site.trusted(browser?.url) else { completionHandler(nil); return }
            let target = FileManager.default.temporaryDirectory
                .appendingPathComponent("MarketLab-" + UUID().uuidString)
                .appendingPathExtension(suffix)
            downloads[ObjectIdentifier(download)] = target
            completionHandler(target)
        }

        func downloadDidFinish(_ download: WKDownload) {
            if let url = downloads.removeValue(forKey: ObjectIdentifier(download)) {
                owner.file = Export(url: url)
            }
        }

        func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
            if let url = downloads.removeValue(forKey: ObjectIdentifier(download)) {
                try? FileManager.default.removeItem(at: url)
            }
        }
    }
}
