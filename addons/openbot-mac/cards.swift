// Inkhop alert cards: a silent floating stack with a moving icon. Started and ended by inkhop_alerts.py.
// Arguments: cards.json dismissed.json samples-folder watcher-pid
// A fuller InkHop watcher passes five instead: cards.json dismissed.json samples-folder-or-"-" alive.json opened.json.
// opened.json is not used here.
// A click opens the chat in OpenBot. For a channel it names the channel and thread for you to choose.
// The cross hides that reminder. Nothing presses, types, answers or approves inside OpenBot.
import Cocoa

struct Card: Codable, Equatable {
    let key, title, question, link, channel, thread, icon: String
    let mascot: String?
}
struct CardList: Codable { let cards: [Card] }

let arguments = CommandLine.arguments
guard arguments.count == 5 || arguments.count == 6 else { exit(2) }
let watcherPID: Int32? = arguments.count == 5 ? Int32(arguments[4]) : nil
let aliveFile: URL? = arguments.count == 6 ? URL(fileURLWithPath: arguments[4]) : nil
if arguments.count == 5 && watcherPID == nil { exit(2) }
let cardsFile = URL(fileURLWithPath: arguments[1])
let dismissedFile = URL(fileURLWithPath: arguments[2])
let samplesFolder: URL? = arguments[3] == "-" ? nil : URL(fileURLWithPath: arguments[3], isDirectory: true)
let icons = ["pencil", "clapper", "paper-plane", "headset-cube", "round-face"]
// The optional mascot pack sits beside the samples folder. inkhop_alerts.py holds the same two lists.
let packFolder = samplesFolder?.deletingLastPathComponent().appendingPathComponent("market/mascots/pack", isDirectory: true)
let mascotSenders = ["claude", "codex", "copilot", "deepseek", "dot", "gemini", "gemma", "glm", "gpt", "grok", "kimi",
                     "llama", "local", "mistral", "perplexity", "qwen"]
let mascotActions = ["approval", "question", "review", "completed"]
let openBotID = "app.openbot.desktop"
let linkPattern = #"^openbot://chat/(local|[A-Za-z0-9-]{1,64})/[A-Za-z0-9][A-Za-z0-9_-]{0,126}(\?thread=[A-Za-z0-9_-]{1,200})?$"#

func safeURL(_ link: String) -> URL? {
    guard link.range(of: linkPattern, options: .regularExpression) != nil, !link.contains("\n") else { return nil }
    return URL(string: link)
}

// A message window takes the keyboard. Hiding hands it to the app before; the cards come back without it.
func giveKeyboardBack() {
    NSApp.hide(nil)
    NSApp.unhideWithoutActivation()
}

func notice(_ detail: String) {
    DispatchQueue.main.async {
        let alert = NSAlert()
        alert.messageText = "Inkhop alerts"
        alert.informativeText = detail
        alert.window.level = .floating
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
        giveKeyboardBack()
    }
}

// MARK: - The watcher that started this window

// With alive.json: the watcher's process number, its start time and a time that it keeps renewing.
struct Life: Decodable {
    let pid: Int32
    let started, at: Double
}
func life() -> Life? {
    guard let file = aliveFile, let data = try? Data(contentsOf: file) else { return nil }
    return try? JSONDecoder().decode(Life.self, from: data)
}
let owner = life()

// Ends this window with its watcher: stopped, killed, replaced or silent for a minute.
func leaveWithoutWatcher() {
    if let watcher = watcherPID {
        if getppid() != watcher { exit(0) }
        return
    }
    guard let first = owner, let now = life(), now.pid == first.pid, now.started == first.started,
          kill(now.pid, 0) == 0, Date().timeIntervalSince1970 - now.at < 60
    else { exit(0) }
}

// That watcher reads cards.lock to see that a window runs, so only one window holds it until it ends.
if aliveFile != nil {
    let path = cardsFile.deletingLastPathComponent().appendingPathComponent("cards.lock").path
    var held = false
    for _ in 0..<20 where !held {
        held = Darwin.open(path, O_RDWR | O_CREAT | O_EXLOCK | O_NONBLOCK, 0o600) >= 0
        if !held { usleep(200_000) }
    }
    if !held { exit(0) }
}

// MARK: - Opening OpenBot

func open(_ link: URL?, in openBot: URL) {
    let options = NSWorkspace.OpenConfiguration()
    options.activates = true
    let failed: (NSRunningApplication?, Error?) -> Void = { process, _ in
        if process == nil { notice("Could not open OpenBot.") }
    }
    if let link = link {
        NSWorkspace.shared.open([link], withApplicationAt: openBot, configuration: options, completionHandler: failed)
    } else {
        NSWorkspace.shared.openApplication(at: openBot, configuration: options, completionHandler: failed)
    }
}

func follow(_ card: Card) {
    let place = card.channel.isEmpty ? "" :
        "channel \"" + card.channel + "\"" + (card.thread.isEmpty ? "" : ", thread \"" + card.thread + "\"")
    guard let openBot = NSWorkspace.shared.urlForApplication(withBundleIdentifier: openBotID) else {
        notice("OpenBot is not installed on this Mac." + (place.isEmpty ? "" : " Find the message in " + place + "."))
        return
    }
    let link = safeURL(card.link)
    if place.isEmpty { // an agent chat or thread: one click
        open(link, in: openBot)
        if link == nil { notice("This reminder has no safe direct link. Find the chat in OpenBot.") }
        return
    }
    // OpenBot has no link to a channel, and the cards cannot tell which server is shown.
    let alert = NSAlert()
    alert.messageText = "Choose the channel yourself"
    alert.informativeText = "Find the message in " + place + ".\n\n"
        + (link == nil ? "Open OpenBot" : "Open OpenBot (it shows the lead agent's chat)")
        + ", check that you are on the right server, then choose that channel in the sidebar."
    alert.addButton(withTitle: "Open OpenBot")
    alert.addButton(withTitle: "Cancel")
    alert.window.level = .floating
    NSApp.activate(ignoringOtherApps: true)
    if alert.runModal() == .alertFirstButtonReturn { open(link, in: openBot) } else { giveKeyboardBack() }
}

// MARK: - Dismissed reminders

var hidden = Set<String>()

func dismiss(_ card: Card) {
    let now = Date().timeIntervalSince1970
    var all = (try? JSONDecoder().decode([String: Double].self, from: Data(contentsOf: dismissedFile))) ?? [:]
    all = all.filter { $0.key.hasPrefix("complete:") || now - $0.value < 30 * 86400 }
    all[card.key] = now
    do {
        try JSONEncoder().encode(all).write(to: dismissedFile, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: dismissedFile.path)
    } catch {
        notice("Could not save the dismissal.")
        return
    }
    hidden.insert(card.key)
    refresh()
}

// MARK: - The stack

let width: CGFloat = 340, height: CGFloat = 104

final class CloseButton: NSButton {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

final class CardView: NSView {
    let card: Card
    let close = CloseButton(title: "\u{2715}", target: nil, action: nil)

    init(_ card: Card) {
        self.card = card
        super.init(frame: NSRect(x: 0, y: 0, width: width, height: height - 6))
        wantsLayer = true
        layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor
        layer?.cornerRadius = 12
        layer?.borderWidth = 2
        layer?.borderColor = NSColor.labelColor.cgColor
        setAccessibilityLabel(card.title + ". " + card.question)

        let picture = NSImageView(frame: NSRect(x: 8, y: 13, width: 72, height: 72))
        let names = (card.mascot ?? "").split(separator: "/").map(String.init) // fixed names only, as below
        if let packFolder = packFolder, names.count == 2 && mascotSenders.contains(names[0]) && mascotActions.contains(names[1]) {
            picture.image = NSImage(contentsOf: packFolder.appendingPathComponent(names[0])
                .appendingPathComponent(names[1] + ".gif"))
        }
        if let samplesFolder = samplesFolder, picture.image == nil && icons.contains(card.icon) { // fixed names only; the feed never chooses a path
            let file = samplesFolder.appendingPathComponent(card.icon).appendingPathComponent("out")
                .appendingPathComponent(card.icon + ".gif")
            picture.image = NSImage(contentsOf: file)
        }
        picture.imageScaling = .scaleProportionallyUpOrDown
        picture.animates = true
        addSubview(picture)

        let title = NSTextField(labelWithString: card.title) // plain text: nothing from the question is interpreted
        title.font = .boldSystemFont(ofSize: 12)
        title.lineBreakMode = .byTruncatingTail
        title.frame = NSRect(x: 88, y: 72, width: width - 120, height: 17)
        addSubview(title)

        let question = NSTextField(wrappingLabelWithString: card.question)
        question.isSelectable = false
        question.font = .systemFont(ofSize: 12)
        question.maximumNumberOfLines = 4
        question.cell?.truncatesLastVisibleLine = true
        question.frame = NSRect(x: 88, y: 6, width: width - 98, height: 62)
        addSubview(question)

        close.isBordered = false
        close.target = self
        close.action = #selector(closed)
        close.setAccessibilityLabel("Dismiss this reminder")
        close.frame = NSRect(x: width - 30, y: 70, width: 24, height: 22)
        addSubview(close)
    }
    required init?(coder: NSCoder) { nil }

    @objc func closed() { dismiss(card) }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? {
        guard let hit = super.hitTest(point) else { return nil }
        return hit === close ? hit : self
    }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .pointingHand) }
    override func mouseDown(with event: NSEvent) {}
    override func mouseUp(with event: NSEvent) {
        if event.clickCount == 1 && bounds.contains(convert(event.locationInWindow, from: nil)) { follow(card) }
    }
}

final class Flipped: NSView { override var isFlipped: Bool { true } }

let app = NSApplication.shared
var panel: NSPanel! // made once the start is over
let stack = Flipped()
var shown = [Card]()

func refresh() {
    leaveWithoutWatcher()
    guard let data = try? Data(contentsOf: cardsFile),
          let list = try? JSONDecoder().decode(CardList.self, from: data) else { return }
    let cards = list.cards.filter { !hidden.contains($0.key) }
    if cards == shown { return }
    shown = cards
    stack.subviews.forEach { $0.removeFromSuperview() }
    guard !cards.isEmpty, let screen = NSScreen.main else { panel.orderOut(nil); return }
    for (index, card) in cards.enumerated() {
        let view = CardView(card)
        view.setFrameOrigin(NSPoint(x: 0, y: CGFloat(index) * height))
        stack.addSubview(view)
    }
    let area = screen.visibleFrame
    let total = CGFloat(cards.count) * height
    let tall = min(total, area.height * 0.7)
    stack.frame = NSRect(x: 0, y: 0, width: width, height: total)
    panel.setFrame(NSRect(x: area.maxX - width - 12, y: area.maxY - tall - 12, width: width, height: tall), display: true)
    panel.orderFrontRegardless()
}

func start() {
    app.setActivationPolicy(.accessory)
    panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: width, height: height),
                    styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.level = .floating
    panel.hidesOnDeactivate = false
    panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
    let scroll = NSScrollView(frame: panel.contentLayoutRect)
    scroll.drawsBackground = false
    scroll.hasVerticalScroller = true
    scroll.scrollerStyle = .overlay
    scroll.documentView = stack
    panel.contentView = scroll
    refresh()
    Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { _ in
        if NSApp.modalWindow == nil && NSEvent.pressedMouseButtons == 0 { refresh() }
    }
}

// app.run() activates the app while it starts. A bare program may not be activated, so it stays one
// until the start is over and only then gets its window, so that the cards do not take the keyboard.
final class Starter: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) { start() }
}
let starter = Starter() // the app holds its delegate weakly
app.delegate = starter
app.run()
