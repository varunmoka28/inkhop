// Inkhop alert cards: a silent floating stack with a moving icon. This is the program inside InkHop Cards.app.
// macOS starts it for inkhop_alerts.py, and it leaves when that watcher stops showing a sign of life.
// Arguments: cards.json dismissed.json samples-folder alive.json opened.json
//
// A click takes you to the chat, channel or thread that the card comes from. A confirmed arrival clears that revision. A handed-off chat remains available from the menu bar.
// OpenBot has no link to a channel. If you allow it, the card selects the channel by name and checks its selected thread. If not, the card says where to go. The cross hides a card without going there.
// A card counts as opened only with proof of arrival. A card that changed or stopped updating presses nothing.
// Nothing here types, answers or approves anything in OpenBot.
//
// A drag moves the whole stack, and it stays where you leave it. The cards shrink until all of them fit on the
// screen. A drawing is a page of your own. It runs no script and loads nothing.
import Cocoa
import ApplicationServices
import QuartzCore
import WebKit

struct Card: Codable, Equatable {
    let key, title, question, link, channel, thread, recovery, icon, serverName: String
    let mark: String          // what a cross or a visit is saved as: the key and these words
    let stale, completion, opened: Bool
    let own: Bool             // from this Mac's own OpenBot database
    let threadUnique: Bool    // one thread of the channel has this title, open, closed and archived ones counted
    let channelUnique: Bool   // one channel of the server has this name, archived ones counted
    let folders: [String]     // the folders around the channel's row, outermost first; empty: not known
    let pinned: Bool          // pinned at the top, outside every folder
    let art: String?          // the name of a drawing of your own
    let mascot: String?       // optional mascot picture: "<sender>/<action>"
    let agentName, agentFacts: String?   // only the question for a new task agent: its name and what the list says
}
let missingCards = "Some cards may be missing. Check OpenBot."
struct PanelStatus: Decodable {
    let feedPartial, feedUnavailable, databaseUnavailable: Bool
    let hiddenCount, reviewCount, localHiddenCount: Int
    let manualRecoveryPending: Bool?

    func lines() -> [String] {
        var result = [String]()
        func count(_ n: Int) -> String { n >= 999999 ? "999999+" : String(n) }
        if feedPartial || feedUnavailable || databaseUnavailable { result.append(missingCards) }
        if hiddenCount > 0 { result.append("Open questions hidden by server: " + count(hiddenCount)) }
        if reviewCount > 0 { result.append("Awaiting review: " + count(reviewCount)) }
        return result
    }

    // The words of the button that brings crossed cards back. Empty: there is nothing to bring back.
    func showHidden(justHidden: Int, asked: Bool) -> String {
        let local = min(localHiddenCount, 999999) + justHidden
        if local == 0 { return "" }
        if asked { return "Bringing back\u{2026}" }
        if local == 1 { return "Show 1 hidden question" }
        return "Show " + (local > 999999 ? "999999+" : String(local)) + " hidden questions"
    }
}
struct CardList: Decodable {
    let cards: [Card]
    let status: PanelStatus
    let checkedAt: TimeInterval

    var fresh: Bool {
        let age = Date().timeIntervalSince1970 - checkedAt
        return age >= 0 && age < 15
    }
}

let arguments = CommandLine.arguments
// Plain globals, so functions and types can read them. A name from a top-level guard is unknown to them.
let cardsFile: URL = {
    guard arguments.count == 6 else { exit(2) }
    return URL(fileURLWithPath: arguments[1])
}()
let dismissedFile = URL(fileURLWithPath: arguments[2])
let samplesFolder: URL? = arguments[3] == "-" ? nil : URL(fileURLWithPath: arguments[3], isDirectory: true)
let aliveFile = URL(fileURLWithPath: arguments[4])
let openedFile = URL(fileURLWithPath: arguments[5])
let icons = ["pencil", "clapper", "paper-plane", "headset-cube", "round-face"]
// The optional mascot pack sits beside the samples folder, or under mascots/ in the state folder.
// inkhop_alerts.py holds the same two lists.
let packFolder = samplesFolder?.deletingLastPathComponent().appendingPathComponent("market/mascots/pack", isDirectory: true)
let mascotSenders = ["claude", "codex", "copilot", "deepseek", "dot", "gemini", "gemma", "glm", "gpt", "grok", "kimi",
                     "llama", "local", "mistral", "perplexity", "qwen"]
let mascotActions = ["approval", "question", "review", "completed"]
let openBotID = "app.openbot.desktop"
let linkPattern = #"^openbot://chat/(local|[A-Za-z0-9-]{1,64})/[A-Za-z0-9][A-Za-z0-9_-]{0,126}(\?thread=[A-Za-z0-9_-]{1,200})?$"#

let app = NSApplication.shared

func safeURL(_ link: String) -> URL? {
    guard link.range(of: linkPattern, options: .regularExpression) != nil, !link.contains("\n") else { return nil }
    return URL(string: link)
}

// Only one card window runs. It holds this lock until it ends; the watcher reads the lock to see that it runs.
// A window of a watcher that just stopped needs a moment to leave.
let onlyOne: Int32 = {
    let path = cardsFile.deletingLastPathComponent().appendingPathComponent("cards.lock").path
    for _ in 0..<20 {
        let handle = open(path, O_RDWR | O_CREAT | O_EXLOCK | O_NONBLOCK, 0o600)
        if handle >= 0 { return handle }
        usleep(200_000)
    }
    exit(0)
}()

// The watcher's sign of life: its process number, its start time and a time that it keeps renewing.
struct Life: Decodable {
    let pid: Int32
    let started, at: Double
}
func life() -> Life? {
    guard let data = try? Data(contentsOf: aliveFile) else { return nil }
    return try? JSONDecoder().decode(Life.self, from: data)
}
let owner: Life = {
    guard let first = life() else { exit(0) }
    return first
}()
// Ends this window with its watcher: stopped, killed, replaced or silent for a minute.
func leaveWithoutOwner() {
    guard let now = life(), now.pid == owner.pid, now.started == owner.started, kill(now.pid, 0) == 0,
          Date().timeIntervalSince1970 - now.at < 60
    else { exit(0) }
}

func readList() -> CardList? {
    leaveWithoutOwner()
    guard let data = try? Data(contentsOf: cardsFile),
          let list = try? JSONDecoder().decode(CardList.self, from: data),
          list.status.hiddenCount >= 0, list.status.reviewCount >= 0, list.status.localHiddenCount >= 0
    else { return nil }
    return list
}

// The list spells out quotation marks and invisible characters. OpenBot shows the name itself.
func plain(_ name: String) -> String {
    let quoted = Data(("[\"" + name + "\"]").utf8)
    return (try? JSONDecoder().decode([String].self, from: quoted))?.first ?? name
}

func place(_ card: Card) -> String {
    if card.channel.isEmpty { return card.recovery }
    return card.thread.isEmpty ? card.channel : card.channel + " \u{203A} " + card.thread
}

// MARK: - What this window remembers

// What a card says in place of its title and question, and the action line below them.
struct Note: Equatable {
    var title = ""
    var words = ""
    var way = ""
    var more = ""         // the long form of that line: shown on hover and read out
    var asks = false      // that line asks macOS for the permission
    var about: Card?      // the note goes when the card no longer says this
    var click = 0         // tells the note of one click from the same words of a later one
}
var clicks = 0
var notes = [String: Note]()
var hidden = Set<String>()     // closed with the cross, until the watcher has taken them off the list
let consumedFile = dismissedFile.deletingLastPathComponent().appendingPathComponent("consumed.json")
var consumed = Set<String>()   // successful clicks awaiting a watcher refresh
var visited = Set<String>()    // opened with a click, until the watcher knows it
var unsaved = [String: [String: Double]]()     // marks not stored yet, by file: they hold only while this program runs

// JSONDecoder can coalesce duplicate keys. Count the fields in this flat
// receipt object before allowing a read-modify-write of the original file.
func clickFieldCount(_ data: Data) -> Int {
    var quoted = false, escaped = false, count = 0
    for byte in data {
        if escaped { escaped = false }
        else if quoted && byte == 92 { escaped = true }
        else if byte == 34 { quoted.toggle() }
        else if !quoted && byte == 58 { count += 1 }
    }
    return count
}

func validClickMark(_ key: String) -> Bool {
    return key.unicodeScalars.count <= 512 && (key.hasPrefix("complete:") ||
        key.range(of: #"@[0-9a-f]{16}\z"#, options: .regularExpression) != nil)
}

@discardableResult func save(_ key: String, in file: URL) -> Bool {
    let now = Date().timeIntervalSince1970
    guard !key.isEmpty, file != consumedFile || validClickMark(key) else { return false }
    unsaved[file.path, default: [:]][key] = now      // waits here until a write to this file succeeds
    do {
        var all = [String: Double]()
        do {
            let data = try Data(contentsOf: file, options: .mappedIfSafe)
            guard data.count <= 32 * 1024 * 1024 else { return false }
            all = try JSONDecoder().decode([String: Double].self, from: data)
            if file == consumedFile {
                guard all.count <= 50000, clickFieldCount(data) == all.count,
                      all.keys.allSatisfy(validClickMark) else { return false }
            }
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile {
            all = [:]
        }
        guard all.allSatisfy({ !$0.key.isEmpty && $0.value.isFinite && $0.value >= 0 && $0.value < 253402300800 })
        else { return false }   // a damaged history is kept as it is
        all.merge(unsaved[file.path] ?? [:]) { _, waiting in waiting }     // each with its own time
        all = all.filter { $0.key.hasPrefix("complete:") || now - $0.value < 7 * 86400 }
        let encoded = try JSONEncoder().encode(all)
        guard all.count <= 50000, encoded.count <= 32 * 1024 * 1024 else { return false }
        try encoded.write(to: file, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        unsaved[file.path] = nil
        return true
    } catch {
        return false
    }
}

// Where a card goes, and what it tells the user. The watcher marks a title that it could not refresh.
func sameRoute(_ one: Card, _ other: Card) -> Bool {
    func bare(_ title: String) -> String {
        title.hasPrefix("(not refreshed) ") ? String(title.dropFirst("(not refreshed) ".count)) : title
    }
    return one.link == other.link && one.channel == other.channel && one.thread == other.thread
        && one.serverName == other.serverName && one.own == other.own && one.threadUnique == other.threadUnique
        && one.channelUnique == other.channelUnique && one.recovery == other.recovery && one.question == other.question
        && bare(one.title) == bare(other.title) && one.completion == other.completion && one.mark == other.mark
        && one.agentName == other.agentName && one.agentFacts == other.agentFacts    // changed terms: another card
}

// The card as the watcher lists it now. nil: not listed once, not up to date, or it says something else.
func currentCard(_ card: Card) -> Card? {
    guard let list = readList(), list.fresh else { return nil }
    let found = list.cards.filter { $0.key == card.key }
    guard found.count == 1, !found[0].stale, sameRoute(found[0], card) else { return nil }
    return found[0]
}

// One way to one place, with a time limit from the click. A click on another card, or the cross, ends it.
final class Trip {
    let card: Card
    let until: Date
    let late: (way: String, words: String)        // what the card says when the time is up
    let clicked = Date()
    private let lock = NSLock()
    private var ended = false
    private var again: Date?      // the second press of a double click on this card, as InkHop heard it

    init(_ card: Card, seconds: TimeInterval, late: (way: String, words: String)) {
        self.card = card
        self.until = Date().addingTimeInterval(seconds)
        self.late = late
    }

    var over: Bool {
        lock.lock()
        defer { lock.unlock() }
        return ended || Date() >= until
    }

    // A click or key counts against the trip only after this moment.
    var since: Date {
        lock.lock()
        defer { lock.unlock() }
        return again ?? clicked
    }

    func pressedAgain() {
        lock.lock()
        again = Date()
        lock.unlock()
    }

    func end() {
        lock.lock()
        ended = true
        lock.unlock()
    }
}

// MARK: - OpenBot's window, read and pressed only after a click on a channel card

// One question to OpenBot. A question that failed is not the same as "there is none": failed is then set.
func answer(_ element: AXUIElement, _ name: String, _ failed: inout Bool) -> CFTypeRef? {
    var result: CFTypeRef?
    switch AXUIElementCopyAttributeValue(element, name as CFString, &result) {
    case .success: return result
    case .noValue, .attributeUnsupported: return nil
    default:
        failed = true
        return nil
    }
}
func value(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var failed = false
    return answer(element, name, &failed)
}
func text(_ element: AXUIElement, _ name: String) -> String { value(element, name) as? String ?? "" }
// The first of these that holds words. A name that could not be read is not an empty name: failed is then set.
func label(_ element: AXUIElement, _ failed: inout Bool) -> String {
    for name in ["AXTitle", "AXDescription", "AXLabel", "AXValue"] {
        var lost = false
        let found = answer(element, name, &lost) as? String ?? ""
        if lost {
            failed = true
            return ""
        }
        if !found.isEmpty { return found }
    }
    return ""
}
func label(_ element: AXUIElement) -> String {
    var failed = false
    return label(element, &failed)
}
func isOn(_ element: AXUIElement) -> Bool { (value(element, "AXValue") as? NSNumber)?.boolValue == true }
func styles(_ element: AXUIElement) -> [String] { value(element, "AXDOMClassList") as? [String] ?? [] }
func children(_ element: AXUIElement) -> [AXUIElement] { value(element, "AXChildren") as? [AXUIElement] ?? [] }
// For a reading that must be complete. nil: the role or the children could not be read, never "there are none".
func roleAndChildren(_ element: AXUIElement) -> (role: String, children: [AXUIElement])? {
    var failed = false
    let role = answer(element, "AXRole", &failed) as? String
    let below = answer(element, "AXChildren", &failed)
    let children = below as? [AXUIElement]
    guard !failed, let known = role, below == nil || children != nil else { return nil }
    return (known, children ?? [])
}
func windows(_ openBot: AXUIElement) -> [AXUIElement] { value(openBot, "AXWindows") as? [AXUIElement] ?? [] }
func press(_ element: AXUIElement) -> AXError {
    AXUIElementPerformAction(element, kAXPressAction as CFString)
}
// The window that the user looks at. Sidebar, server and heading are all read from this one window.
func activeWindow(_ openBot: AXUIElement) -> AXUIElement? {
    for name in ["AXFocusedWindow", "AXMainWindow"] {
        if let found = value(openBot, name), CFGetTypeID(found) == AXUIElementGetTypeID() {
            return (found as! AXUIElement)
        }
    }
    return nil
}

// The first element of a window that fits. The sidebar and the messages are not searched for anything else.
func find(_ window: AXUIElement, _ stop: () -> Bool, _ fits: (AXUIElement) -> Bool) -> AXUIElement? {
    var level = [window], left = 6000
    while !level.isEmpty && left > 0 {
        var next = [AXUIElement]()
        for element in level where left > 0 {
            if stop() { return nil }
            left -= 1
            if fits(element) { return element }
            if text(element, "AXDOMIdentifier") != "agent-sidebar" && text(element, "AXSubrole") != "AXLandmarkMain" {
                next += children(element)
            }
        }
        level = next
    }
    return nil
}

func sidebar(_ window: AXUIElement, _ stop: () -> Bool) -> AXUIElement? {
    find(window, stop) { text($0, "AXDOMIdentifier") == "agent-sidebar" }
}

// What a window shows around its conversation: the server buttons and the main area. Nothing inside the main area
// is visited here, so no message is read.
struct Places {
    var menus = [String]()            // labels of server menu buttons
    var drawnNames = [String]()       // the server name that each of them draws, "" when it shows none
    var rail = [String]()             // labels of the pressed buttons of a server rail
    var servers = [String]()          // labels of all server buttons of that rail, pressed or not
    var folded = false                // the rail keeps some servers in a folder, out of view
    var panels = [AXUIElement]()      // main conversation areas
    var whole = false
}
func survey(_ window: AXUIElement, _ stop: () -> Bool) -> Places {
    var found = Places(), left = 6000, unread = false
    var level = [(element: window, pages: false, rail: false)]
    while !level.isEmpty && left > 0 && !stop() {
        var next = [(element: AXUIElement, pages: Bool, rail: Bool)]()
        for (element, pages, rail) in level where left > 0 {
            if stop() { break }
            left -= 1
            // Classes that could not be read may be those of a server button: the survey is then not complete.
            let style = answer(element, "AXDOMClassList", &unread) as? [String] ?? []
            if style.contains("conversation-panel") {
                found.panels.append(element)
                continue
            }
            if text(element, "AXSubrole") == "AXLandmarkMain" { continue }
            if rail && style.contains("server-rail-button") {
                if style.contains("server-rail-folder") {
                    found.folded = true
                } else if !style.contains("server-rail-action") {
                    let name = label(element, &unread)
                    if name.isEmpty { unread = true }      // a server without a name could be any server
                    found.servers.append(name)
                    if isOn(element) { found.rail.append(name) }
                }
                continue
            }
            guard let part = roleAndChildren(element) else {
                unread = true
                continue
            }
            let role = part.role
            // Every button of a server rail is marked as one. One that is not could be a server too.
            if rail && ["AXButton", "AXPopUpButton", "AXMenuButton", "AXCheckBox", "AXRadioButton", "AXLink"]
                .contains(role) {
                unread = true
                continue
            }
            if role == "AXButton" || role == "AXPopUpButton" || role == "AXMenuButton" {
                // A thread in the sidebar may carry any title, so the words alone make no server button.
                let name = label(element, &unread)
                if name.hasPrefix("Open server menu for ")
                    && (pages || style.contains("sidebar-server-name") || style.contains("window-rail-server")) {
                    let inner = find(element, stop, { styles($0).contains("sidebar-server-name-label") })
                    let shown = pieces(inner ?? element)
                    if shown == nil { unread = true }
                    found.menus.append(name)
                    found.drawnNames.append(drawn((shown ?? []).joined(separator: " ")))
                }
                continue
            }
            let group = role == "AXGroup" ? label(element, &unread) : ""
            let inPages = pages || group == "Pages"
            let inRail = rail || style.contains("server-rail")
            for child in part.children { next.append((child, inPages, inRail)) }
        }
        level = next
    }
    found.whole = level.isEmpty && left > 0 && !stop() && !unread
    return found
}

// Does this window show the server of the card? Only one server button proves it: the server menu button, or the
// pressed button of the server rail. No name, no button, two buttons or other words prove nothing. The words must
// also fit one server only: "Open server menu for Work, West" is not proof of "Work".
func showsServer(_ card: Card, _ places: Places) -> Bool {
    let name = plain(card.serverName)
    // Every computer calls its own server "Local", so a list from elsewhere cannot mean this Mac's by that name.
    guard places.whole, !name.isEmpty, card.own || name != "Local",
          places.menus.count + places.rail.count == 1 else { return false }
    if let label = places.menus.first, let drawnName = places.drawnNames.first {
        let start = "Open server menu for " + name
        // A drawn name decides. Without one, only the whole label counts, and no name that holds a comma.
        if drawnName.isEmpty { return label == start && !name.contains(",") }
        return drawnName == name && (label == start || label.hasPrefix(start + ", "))
    }
    // A rail button reads "<name> server", then OpenBot's own notes. Only those notes are taken off its end.
    let notes = ["on this computer", "notifications muted", "asleep", "waking",
                 "connecting", "offline", "error", "incompatible"]
    var rest = places.rail[0], taken = [String]()
    while let note = notes.first(where: { rest.hasSuffix(", " + $0) }) {
        rest = String(rest.dropLast(note.count + 2))
        taken.append(note)
    }
    return rest == name + " server" || (card.own && taken.contains("on this computer") && rest.hasSuffix(" server"))
}

// Can the shown server be told apart from every other one? Names may repeat: a server calls itself what it likes,
// and many keep "OpenBot". The server menu button names only the open server, so it never proves this. A server
// rail does: this Mac's button says "on this computer", and another server's name must be on one button only,
// with none folded away.
func toldApart(_ card: Card, _ places: Places) -> Bool {
    guard showsServer(card, places), let pressed = places.rail.first else { return false }
    let here = ", on this computer"
    if card.own { return pressed.contains(here) && places.servers.filter { $0.contains(here) }.count == 1 }
    let start = plain(card.serverName) + " server"
    return !places.folded && places.servers.filter { $0 == start || $0.hasPrefix(start + ", ") }.count == 1
}

// The text pieces of an element, in reading order, as OpenBot draws them. nil: one of them could not be read.
func pieces(_ element: AXUIElement) -> [String]? {
    var parts = [String](), queue = [element], left = 60
    while let next = queue.first, parts.count < 3, left > 0 {
        queue.removeFirst()
        left -= 1
        guard let item = roleAndChildren(next) else { return nil }
        if item.role == "AXStaticText" {
            var failed = false
            let part = label(next, &failed)
            if failed { return nil }
            if !part.trimmingCharacters(in: .whitespaces).isEmpty { parts.append(part) }
        } else {
            queue = item.children + queue
        }
    }
    return parts
}

struct Control {
    enum Kind { case row, button, tab }
    let element: AXUIElement
    let kind: Kind
    let label: String
    let expanded: Bool?      // nil: it folds nothing
    let chosen: Bool         // the row, thread or tab that OpenBot shows now
    let folder: Bool         // the head of a folder
    var list = ""            // the thread list around it, by its label
    var threadName: String? = nil
    var leaf = false
    var unread = false       // a row whose choice could not be read: not the same as not chosen
}

// Read only the title subtree. Status, unread counts and timestamps are siblings.
func threadTitle(_ control: AXUIElement, _ titleClass: String, _ stop: () -> Bool, _ failed: inout Bool) -> String? {
    var titles = [String](), budget = 100
    func visit(_ node: AXUIElement, inside: Bool, parts: inout [String]) -> Bool {
        guard budget > 0, !stop(), let part = roleAndChildren(node) else { return false }
        budget -= 1
        var failed = false
        let classes = answer(node, "AXDOMClassList", &failed) as? [String] ?? []
        guard !failed else { return false }
        let starts = classes.contains(titleClass)
        var words = [String]()
        if (inside || starts) && part.role == "AXStaticText" {
            let word = label(node, &failed)
            guard !failed, !word.isEmpty else { return false }
            words.append(word)
        } else {
            for child in part.children {
                guard visit(child, inside: inside || starts, parts: &words) else { return false }
            }
        }
        if starts {
            guard !inside, !words.isEmpty else { return false }
            guard let title = exactTitle(words, numbered: classes.contains("agent-threads-title-numbered")) else {
                return false
            }
            titles.append(title)
        } else if inside { parts += words }
        return true
    }
    var unused = [String]()
    guard visit(control, inside: false, parts: &unused), titles.count <= 1 else { failed = true; return nil }
    return titles.first
}

// Everything in the sidebar that can be pressed, in reading order. Not whole: cut short, filtered by a search, or
// a part of it could not be read.
func controls(_ bar: AXUIElement, _ stop: () -> Bool, threadList: String? = nil) -> (list: [Control], whole: Bool) {
    var found = [Control](), left = 6000, head = false, whole = true
    func visit(_ element: AXUIElement, _ threads: String) {
        guard left > 0, !stop() else { whole = false; return }
        left -= 1
        guard let part = roleAndChildren(element) else { whole = false; return }
        var failed = false
        defer { if failed { whole = false } }
        switch part.role {
        case "AXCheckBox":       // a chat, a channel or a person
            head = false
            let on = value(element, "AXValue") as? NSNumber
            found.append(Control(element: element, kind: .row, label: label(element, &failed), expanded: nil,
                                 chosen: on?.boolValue == true, folder: false, unread: on == nil))
        case "AXButton":
            let expanded = answer(element, "AXExpanded", &failed) as? Bool
            let folder = head && expanded != nil      // the first control of a section folds it
            if folder { head = false }
            let current = answer(element, "AXARIACurrent", &failed) as? String ?? ""
            let state = answer(element, "AXValue", &failed) as? NSNumber
            let chosen = (!current.isEmpty && current != "false") || state?.boolValue == true
            found.append(Control(element: element, kind: .button, label: label(element, &failed), expanded: expanded,
                                 chosen: chosen, folder: folder, list: threads,
                                 threadName: threads == threadList ? threadTitle(element, "sidebar-thread-title", stop, &failed) : nil,
                                 leaf: part.children.isEmpty))
        case "AXRadioButton":
            found.append(Control(element: element, kind: .tab, label: label(element, &failed), expanded: nil,
                                 chosen: isOn(element), folder: false))
        case "AXTextField":
            let typed = answer(element, "AXValue", &failed) as? String ?? ""
            if !typed.isEmpty { whole = false }      // a search hides rows
        case "AXPopUpButton", "AXMenuButton", "AXStaticText", "AXImage":
            break
        default:
            var named = threads
            let section = answer(element, "AXSubrole", &failed) as? String == "AXLandmarkRegion"
            if section { head = true }
            if part.role == "AXList" || part.role == "AXGroup" {
                let name = label(element, &failed)
                if name.hasPrefix("Threads of ") { named = name }
            }
            for child in part.children { visit(child, named) }
            if section { head = false }
        }
    }
    visit(bar, "")
    return (found, whole)
}

// The heading of the open channel: the button with its name, and its open threads as tabs or, when there is
// little room, as one name. A pinned channel and a narrow sidebar have no other thread list. The heading is a
// direct child of the main area. The other children hold the messages and are never read.
struct Heading {
    var threads = [Control]()
    var titles = [Control]()
}
// nil: this window shows no one heading, or it was not read to the end.
func openHeading(_ window: AXUIElement, _ stop: () -> Bool) -> Heading? {
    let places = survey(window, stop)
    guard places.whole, places.panels.count == 1 else { return nil }
    guard let panel = roleAndChildren(places.panels[0]) else { return nil }
    var found = Heading(), left = 1500, unread = false
    let headers = panel.children.filter {
        (answer($0, "AXDOMClassList", &unread) as? [String])?.contains("conversation-header") == true
    }
    guard !unread, headers.count == 1 else { return nil }
    func visit(_ element: AXUIElement) {
        guard left > 0, !stop() else { return }
        left -= 1
        guard let part = roleAndChildren(element) else { unread = true; return }
        let style = answer(element, "AXDOMClassList", &unread) as? [String] ?? []
        let tab = style.contains("agent-threads-tab")
        if tab || style.contains("agent-threads-switcher") {
            let name = label(element, &unread)
            let selected: Bool
            let title: String?
            if tab {
                let marked = answer(element, "AXSelected", &unread) as? NSNumber
                let state = answer(element, "AXValue", &unread) as? NSNumber
                if marked == nil && state == nil { unread = true }
                if let marked = marked, let state = state, marked.boolValue != state.boolValue { unread = true }
                selected = (marked ?? state)?.boolValue == true
                let child = threadTitle(element, "agent-threads-tab-title", stop, &unread)
                let help = answer(element, "AXHelp", &unread) as? String ?? ""
                title = tabTitle(child, help: help, label: name, leaf: part.children.isEmpty)
            } else {
                selected = name.hasPrefix("Thread: ")
                let compact = compactTitle(name)
                let child = threadTitle(element, "agent-threads-tab-title", stop, &unread)
                title = child == nil || child == compact ? compact : nil
            }
            found.threads.append(Control(element: element, kind: tab ? .tab : .button, label: name, expanded: nil,
                                         chosen: selected, folder: false, threadName: title))
        } else if style.contains("conversation-title") && style.contains("channel-title") {
            found.titles.append(Control(element: element, kind: .button, label: label(element, &unread), expanded: nil,
                                        chosen: false, folder: false))
        } else {
            for child in part.children { visit(child) }
        }
    }
    visit(headers[0])
    return left > 0 && !stop() && !unread ? found : nil
}

// Pure selection rule shared with the offline fixture.
func exactTitle(_ words: [String], numbered: Bool) -> String? {
    guard !words.isEmpty, !words[0].isEmpty else { return nil }
    if !numbered { return words.count == 1 ? words[0] : nil }
    if words.count == 1 { return words[0].range(of: #"\S #[0-9]+$"#, options: .regularExpression) == nil ? nil : words[0] }
    guard words.count == 2, words[1].range(of: #"^ ?#[0-9]+$"#, options: .regularExpression) != nil else { return nil }
    return words[0] + " " + words[1].trimmingCharacters(in: .whitespaces)
}
func compactTitle(_ label: String) -> String? {
    guard label.hasPrefix("Thread: "), label.count > "Thread: ".count else { return nil }
    return String(label.dropFirst("Thread: ".count))
}

func tabTitle(_ child: String?, help: String, label: String, leaf: Bool) -> String? {
    if let child = child { return help.isEmpty || help == child ? child : nil }
    guard leaf, !label.isEmpty else { return nil }
    if !help.isEmpty { return threadLabel(label, corroborates: help, sidebar: false) ? help : nil }
    // A no-help leaf can identify an idle tab. A possible status suffix is ambiguous.
    let decoration = #" (Thinking|Working|Waiting( for .+)?|Failed|[0-9]+ (new repl(y|ies)|unread.*))$"#
    return label.range(of: decoration, options: .regularExpression) == nil ? label : nil
}

func sidebarLabel(_ label: String, corroborates title: String) -> Bool {
    return threadLabel(label, corroborates: title, sidebar: true)
}

func threadLabel(_ label: String, corroborates title: String, sidebar: Bool) -> Bool {
    // A time belongs only to a sidebar row corroborating a separately named tab.
    let status = #"(?: (?:Thinking|Working|Waiting(?: for (?:your answer|your approval|you in the browser|replies))?|Failed))?"#
    let replies = #"(?: (?:1 new reply|[0-9]+ new replies))?"#
    let month = #"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"#
    let day = #"(?:[1-9]|[12][0-9]|3[01])"#
    let clock = #"(?:(?:0?[1-9]|1[0-2]):[0-5][0-9][ \u00A0\u202F][AP]M|(?:[01]?[0-9]|2[0-3]):[0-5][0-9])"#
    let time = sidebar ? "(?: (?:" + clock + "|" + month + " " + day + "|" + day + " " + month + "))?" : ""
    let pattern = #"\A"# + NSRegularExpression.escapedPattern(for: title) + status + replies + time + #"\z"#
    return !title.isEmpty && label.range(of: pattern, options: .regularExpression) != nil
}

typealias ThreadChoice = (title: String?, chosen: Bool)
func selectedThread(_ wanted: String, _ header: [ThreadChoice], _ sidebar: [ThreadChoice]) -> Bool {
    guard !wanted.isEmpty, header.allSatisfy({ $0.title?.isEmpty == false }),
          header.filter({ $0.title == wanted }).count == 1,
          sidebar.filter({ $0.title == wanted }).count <= 1 else { return false }
    let active = header.filter { $0.chosen }, marked = sidebar.filter { $0.chosen }
    return active.count == 1 && active[0].title == wanted &&
        (marked.isEmpty || (marked.count == 1 && marked[0].title == wanted))
}

func sidebarChoices(_ rows: [Control], header: [Control]) -> [ThreadChoice] {
    rows.map { row in
        if let title = row.threadName { return (title, row.chosen) }
        guard row.leaf else { return (nil, row.chosen) }
        let candidates = header.compactMap { $0.threadName }.filter { sidebarLabel(row.label, corroborates: $0) }
        return (candidates.count == 1 ? candidates[0] : nil, row.chosen)
    }
}

func choices(_ controls: [Control]) -> [ThreadChoice] {
    controls.map { ($0.threadName, $0.chosen) }
}

enum Match { case yes, no, unclear }

// A name as OpenBot draws it: a run of spaces reads as one. == already holds two Unicode spellings of a letter equal.
func drawn(_ name: String) -> String { name.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ") }

// Is this the row of the folder with this name? A label may go on with a count.
func folderRow(_ label: String, _ name: String) -> Bool {
    let full = drawn(label), wanted = drawn(name)
    return full == wanted || [", ", ". ", " ("].contains {
        full.hasPrefix(wanted + $0) && full.dropFirst((wanted + $0).count).first?.isNumber == true
    }
}

// Is this row the channel with exactly this name? After the name, the label ends or goes on with "," or ". ".
// The label alone cannot tell: a channel may be named "Sales, West" or even "Sales, pinned channel". So the name
// that the row draws first must be the wanted one, on every kind of row.
func channelRow(_ row: Control, _ wanted: String) -> Match {
    let full = row.label
    if full.hasPrefix(wanted + ", pinned agent") { return .no }
    let pinned = full == wanted + ", pinned channel" || full.hasPrefix(wanted + ", pinned channel. ")
    guard full == wanted || full.hasPrefix(wanted + ", ") || full.hasPrefix(wanted + ". ") else { return .no }
    guard let shown = pieces(row.element) else { return .unclear }
    let title = shown.first ?? ""
    if drawn(title) != drawn(wanted) {
        if title.count > wanted.count && title.hasPrefix(wanted) && full.hasPrefix(title) { return .no }
        if !title.isEmpty || full != wanted { return .unclear }      // it draws another name, or none to go by
    }
    // The rows of agents and channels read alike. Their style names tell them apart.
    let style = styles(row.element)
    if style.contains("channel-row") { return .yes }
    if style.contains("sidebar-pinned-row") { return pinned ? .yes : .unclear }
    return style.contains("agent-row") ? .no : .unclear
}

// Is the channel that is open the wanted one? A name that the heading's button shows decides. The Mac shows no parts
// of a plain button, only its label, "Channel settings" or "Open main chat", the same for every channel. Then the
// proof is the wanted row being the chosen one in two looks in a row: OpenBot marks the row and draws this button
// from the one channel that is open.
func headingShows(_ heading: Heading, _ channel: String, _ rowHeld: Bool, _ stop: () -> Bool) -> Bool {
    guard heading.titles.count == 1 else { return false }
    let title = heading.titles[0]
    let inner = find(title.element, stop, { styles($0).contains("conversation-title-heading") })
    var failed = false
    let own = inner.map { label($0, &failed) } ?? ""
    guard let shown = pieces(inner ?? title.element), !failed else { return false }
    let read = drawn(shown.first ?? own)
    if !read.isEmpty { return read == drawn(channel) }
    return rowHeld && !stop() && (title.label == "Channel settings" || title.label == "Open main chat")
}

// A channel row with the threads that are listed under it.
struct Entry {
    let row: Control
    let threads: [Control]
}
func entry(_ list: [Control], _ at: Int, _ channel: String) -> Entry {
    let after = Array(list[(at + 1)...].prefix(while: { $0.kind == .button && !$0.folder }))
    let name = "Threads of " + channel
    guard let start = after.firstIndex(where: { $0.expanded != nil && $0.label == name }) else {
        return Entry(row: list[at], threads: [])
    }
    let inList = Array(after[(start + 1)...].prefix(while: { $0.list == name }))
    return Entry(row: list[at], threads: inList.filter { $0.expanded == nil && $0.label != "Show less"
        && $0.label.range(of: "^Show [0-9]+ more$", options: .regularExpression) == nil })
}

enum Arrival { case there, channel, twice, maybeTwice, unsure, nowhere, closed, server, sameName, changed, left }

// How a click went, to find out what is slow. A line holds the seconds since the click and one of the fixed
// reasons written in this program: a StaticString cannot carry words from the screen.
let stepsFile = cardsFile.deletingLastPathComponent().appendingPathComponent("steps.log")
func step(_ trip: Trip, _ reason: StaticString) {
    let line = String(format: "%.0f %.2f ", trip.clicked.timeIntervalSince1970, Date().timeIntervalSince(trip.clicked))
        + "\(reason)\n"
    let size = (try? FileManager.default.attributesOfItem(atPath: stepsFile.path))?[.size] as? Int ?? 0
    let handle = open(stepsFile.path, O_WRONLY | O_CREAT | O_APPEND | (size > 65536 ? O_TRUNC : 0), 0o600)
    guard handle >= 0 else { return }
    _ = line.withCString { write(handle, $0, strlen($0)) }
    close(handle)
}

// OpenBot describes its window only while a program asks for it. InkHop never switches that off again: OpenBot
// answers "off" also while it is on, and a row says only about two seconds after the switch whether it is chosen.
func describe(_ openBot: AXUIElement) {
    AXUIElementSetAttributeValue(openBot, "AXManualAccessibility" as CFString, kCFBooleanTrue)
}

// Whether nobody pressed a mouse button or a key on this Mac since that moment. Asked of the hardware and of the
// whole session, where input from screen sharing may show only. No clear answer counts as a press.
func untouched(since moment: Date) -> Bool {
    for state in [CGEventSourceStateID.hidSystemState, .combinedSessionState] {
        for type in [CGEventType.leftMouseDown, .rightMouseDown, .otherMouseDown, .keyDown] {
            let idle = CGEventSource.secondsSinceLastEventType(state, eventType: type)
            // The time passed is read after the answer, so a slow answer cannot hide a press.
            guard idle.isFinite, idle >= 0, idle > Date().timeIntervalSince(moment) else { return false }
        }
    }
    return true
}

// Presses the channel in OpenBot, never a thread or a folder. Runs beside the cards, which stay usable.
// A name that fits two entries is never pressed, and an incomplete reading decides nothing.
func choose(_ trip: Trip, _ process: NSRunningApplication) -> Arrival {
    let channel = plain(trip.card.channel), thread = plain(trip.card.thread)
    let openBot = AXUIElementCreateApplication(process.processIdentifier)
    AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(), 1)   // seconds for one question to OpenBot
    describe(openBot)

    let start = Date()
    let wait = trip.until.timeIntervalSince(start) * 0.6
    var patience = start.addingTimeInterval(wait)        // counted again from every press
    var window: AXUIElement?
    var triedAll = false
    var settle = start.addingTimeInterval(2)      // rows may still be coming until then
    var tapped = 0, pressed = 0, again = start, rowAgain = start
    step(trip, "search")

    func stop() -> Bool { trip.over || !process.isActive }
    // The chosen row as last seen. It may change or disappear: OpenBot redraws its list, and "Unread" drops a chat
    // once it is read. Only after a click or key press since the card does that count as a switch by the user.
    var selected: AXUIElement?, switched = false, looked = false      // looked: a whole list was read, also an empty one
    var skipped = false      // the last tap pressed nothing and no fault: look again
    // macOS can count a press a moment before InkHop hears of it, so "touched" is asked once more.
    func quiet() -> Bool {
        if untouched(since: trip.since) { return true }
        Thread.sleep(forTimeInterval: 0.2)
        return untouched(since: trip.since)
    }
    func moved() -> Bool { switched || selected.map { !isOn($0) } ?? false }
    // Every press needs the same window in front, the same card and time left. nil: go on, see skipped.
    func tap(_ control: Control, _ what: StaticString, saying words: String? = nil) -> Arrival? {
        skipped = false
        func look() -> Arrival? { skipped = true; return nil }
        if stop() { return .left }
        guard let here = window else { return .left }
        guard currentCard(trip.card) != nil else { return .changed }
        // With no chosen row in view yet, moved() has nothing to watch: read the sidebar afresh before the press.
        if selected == nil {
            var on = [Control]()
            while true {
                guard let bar = sidebar(here, stop) else { return .unsure }
                let read = controls(bar, stop)
                guard read.whole else { return .unsure }
                if !read.list.contains(where: { $0.unread }) {
                    on = read.list.filter { $0.kind == .row && $0.chosen }
                    break
                }
                // A row does not say yet whether it is chosen: look again, and press nothing until all do.
                if Date() >= patience { return .unsure }
                Thread.sleep(forTimeInterval: 0.25)
                if stop() { return .left }
            }
            if on.contains(where: { channelRow($0, channel) != .yes }) && (on.count > 1 || !quiet()) {
                return .left
            }
            if !on.isEmpty { return look() }      // a row is chosen by now: press nothing, the next look takes it
            guard currentCard(trip.card) != nil else { return .changed }
        }
        guard let now = activeWindow(openBot), CFEqual(here, now) else { return .left }
        if stop() { return .left }      // the cross or another click can come while the card is looked up
        if moved() { return quiet() ? look() : .left }
        if let words = words, label(control.element) != words { return look() }   // it says something else by now
        step(trip, what)
        let answer = press(control.element)
        // No answer within a second is no refusal: the press may have worked, so the next look decides.
        guard answer == .success || answer == .cannotComplete else {
            step(trip, "press refused")
            return .unsure
        }
        if answer == .cannotComplete { step(trip, "press not answered, look again") }
        patience = Date().addingTimeInterval(wait)
        Thread.sleep(forTimeInterval: 0.4)
        return nil
    }
    func leave(_ arrival: Arrival, _ why: StaticString) -> Arrival {
        step(trip, why)
        return arrival
    }

    var chosenBefore = false, rowHeld = false      // the wanted row was the chosen one in the look before

    // The heading, only while it is proven to be the wanted channel's. No arrival, and no "is open", without it.
    func proven() -> Heading? {
        guard let here = window, let heading = openHeading(here, stop), headingShows(heading, channel, rowHeld, stop)
        else { return nil }
        return heading
    }

    var first = true
    while !stop() {
        if !first { Thread.sleep(forTimeInterval: 0.25) }
        first = false
        if stop() { break }
        rowHeld = chosenBefore
        chosenBefore = false
        guard let front = activeWindow(openBot) else { continue }
        if window == nil { window = front }
        guard let here = window, CFEqual(here, front) else { return leave(.left, "left: another window") }
        guard let bar = sidebar(here, stop) else { continue }
        let threadList = thread.isEmpty ? nil : "Threads of " + channel
        let read = controls(bar, stop, threadList: threadList), list = read.list
        if !read.whole {
            if Date() < patience { continue }
            return leave(.unsure, "unsure: sidebar not read to the end")
        }
        if list.contains(where: { $0.unread }) {      // not read to the end yet: OpenBot fills this in late
            if Date() < patience { continue }
            return leave(.unsure, "unsure: a row's choice not read")
        }
        // A choice that changed or went is the user's only after a click or key press. Without one, InkHop goes on
        // from what is chosen now: one row, or none yet. Two chosen rows prove nothing.
        let on = list.filter { $0.kind == .row && $0.chosen }
        if pressed > 0, let own = on.first(where: { channelRow($0, channel) == .yes }) {
            selected = own.element
        } else if let was = selected, !on.contains(where: { CFEqual($0.element, was) }) {
            if on.count <= 1 && quiet() { selected = on.first?.element }
            else { switched = true }
        } else if !looked {
            selected = on.first?.element
        } else if selected == nil && !on.isEmpty {
            // None was chosen. The wanted row may show up; any other only without a click or key press.
            if let own = on.first(where: { channelRow($0, channel) == .yes }) { selected = own.element }
            else if on.count == 1 && quiet() { selected = on[0].element }
            else { switched = true }
        }
        looked = true
        if switched { return leave(.left, "left: another channel chosen") }
        if !showsServer(trip.card, survey(here, stop)) {
            if Date() < patience { continue }
            return leave(.server, "server not proven")
        }
        if !list.contains(where: { $0.kind == .row }) && Date() < start.addingTimeInterval(2) { continue }

        var found = [Entry](), doubt = false
        for at in list.indices where list[at].kind == .row {
            switch channelRow(list[at], channel) {
            case .yes: found.append(entry(list, at, channel))
            case .unclear: doubt = true
            case .no: break
            }
        }
        // A name that the server has only once is pressed as soon as its row shows. Any other name counts as the
        // only one after a look at every channel: the all list, and no folder closed. Folders are never pressed.
        if !(trip.card.channelUnique && found.count == 1 && !doubt) {
            if let all = list.first(where: { $0.kind == .tab }), !all.chosen {
                if !triedAll {
                    triedAll = true
                    if let failed = tap(all, "press all list") { return leave(failed, "end at all list") }
                    if skipped { triedAll = false; continue }
                    settle = Date().addingTimeInterval(1.5)
                }
                if Date() < patience { continue }
                return leave(.unsure, "unsure: all list not chosen")
            }
        }

        if found.count > 1 { return leave(.twice, "name twice") }
        if doubt {
            if Date() < patience { continue }
            return leave(.unsure, "unsure: row unclear")
        }
        // A closed folder can hide the channel, or a second one of the same name. You open it, not InkHop.
        // A folder is blamed only for a row that was not found, and only one that can hold it: one of the card's
        // folders, or any folder when the card does not know them.
        let shut = list.filter { $0.folder && $0.expanded == false }.map { $0.label }
        if found.isEmpty {
            let own = trip.card.folders.map(plain)
            if !shut.isEmpty && (own.isEmpty || own.contains { name in shut.contains { folderRow($0, name) } }) {
                if Date() < settle { continue }
                return leave(.closed, "folder closed")
            }
            if Date() < patience { continue }
            return leave(.nowhere, "row not found")
        }
        // A second channel of this name may sit in a closed folder, so the one in view is not pressed.
        if !trip.card.channelUnique && !shut.isEmpty {
            if Date() < settle { continue }
            return leave(.maybeTwice, "name may be twice")
        }
        let target = found[0]

        // The channel first: nothing in its thread list is needed for that, and a long list cannot hold it up.
        if !target.row.chosen {
            if pressed < 2 && Date() >= rowAgain {
                pressed += 1
                rowAgain = Date().addingTimeInterval(1.5)
                if let failed = tap(target.row, "press channel") { return leave(failed, "end at channel") }
                if skipped { pressed -= 1; rowAgain = Date() }
                continue
            }
            if Date() < patience { continue }
            return leave(.unsure, "unsure: channel not chosen")
        }
        chosenBefore = true
        // Read again after the heading: a switch to another channel in between must not count for this one.
        func held() -> Bool { !stop() && isOn(target.row.element) }
        // The sidebar read once more, to the end: the wanted row is the one chosen row. Two chosen rows prove nothing.
        func selectedEntry() -> Entry? {
            guard !stop(), let bar = sidebar(here, stop) else { return nil }
            let again = controls(bar, stop, threadList: threadList)
            guard again.whole, !again.list.contains(where: { $0.unread }) else { return nil }
            let on = again.list.indices.filter { again.list[$0].kind == .row && again.list[$0].chosen }
            guard on.count == 1, CFEqual(again.list[on[0]].element, target.row.element),
                  channelRow(again.list[on[0]], channel) == .yes else { return nil }
            return entry(again.list, on[0], channel)
        }
        // The row is chosen. From here on the heading must name the channel before anything is pressed or claimed.
        guard let heading = proven() else {
            if !rowHeld || Date() < patience { continue }
            return leave(.unsure, "unsure: heading does not name the channel")
        }
        // Everything is read first, then the chosen row once more. Changed: press nothing and claim nothing.
        let title = heading.titles[0]
        let marked = (heading.threads + target.threads).contains { $0.chosen }
        if !held() {
            chosenBefore = false
            if Date() < patience && quiet() { continue }
            return leave(.unsure, "unsure: channel changed")
        }
        let main = title.label == "Channel settings" && !marked
        if !thread.isEmpty || main {
            guard let latest = proven(), let currentEntry = selectedEntry() else {
                if Date() < patience { continue }
                return leave(.unsure, "unsure: selection changed")
            }
            if !thread.isEmpty {
                guard trip.card.threadUnique else { return leave(.channel, "channel only: ambiguous thread") }
                guard title.label == "Open main chat", latest.titles[0].label == "Open main chat",
                      selectedThread(thread, choices(heading.threads), sidebarChoices(target.threads, header: heading.threads)),
                      selectedThread(thread, choices(latest.threads), sidebarChoices(currentEntry.threads, header: latest.threads)) else {
                    if Date() < patience && quiet() { continue }
                    return leave(.channel, "channel only: pick the thread")
                }
            } else if latest.titles[0].label != "Channel settings" ||
                        (latest.threads + currentEntry.threads).contains(where: { $0.chosen }) {
                if Date() < patience { continue }
                return leave(.unsure, "unsure: channel changed")
            }
            guard toldApart(trip.card, survey(here, stop)) else {
                if Date() < patience { continue }
                return leave(.sameName, "server not checked")
            }
            guard let current = activeWindow(openBot), CFEqual(current, here), !stop(), held(),
                  currentCard(trip.card) != nil else { return .unsure }
            return leave(.there, "there: heading")
        }
        // tap reads the words again right before the press: on an open channel this button opens its settings.
        if title.label == "Open main chat" && tapped < 2 && Date() >= again {
            tapped += 1
            again = Date().addingTimeInterval(2)
            if let failed = tap(title, "press main chat", saying: "Open main chat") {
                return leave(failed, "end at main chat")
            }
            if skipped { tapped -= 1; again = Date() }
            continue
        }
        if Date() < patience { continue }
        return leave(.unsure, "unsure: heading does not show the channel")
    }
    return leave(.left, "stopped: time, cross, other click or OpenBot not in front")
}

// MARK: - The way there

let road = DispatchQueue(label: "inkhop.cards.openbot", qos: .userInitiated)
var trip: Trip?
var leaving: (key: String, front: Bool, click: Int)?      // this card says how it got there, then leaves

var describedCards = Set<String>(), describedProcess: pid_t = 0

// As soon as a channel card shows, so that OpenBot's rows say what is chosen by the time of the click. Nothing is
// read or pressed here, and no permission is asked.
func describeForCards(_ cards: [Card]) {
    guard AXIsProcessTrusted(),
          let process = NSRunningApplication.runningApplications(withBundleIdentifier: openBotID).first else {
        describedCards = []
        return
    }
    let pid = process.processIdentifier, keys = Set(cards.filter { !$0.channel.isEmpty }.map { $0.key })
    let new = pid != describedProcess ? !keys.isEmpty : !keys.isSubset(of: describedCards)
    describedCards = keys
    describedProcess = pid
    if new { road.async { describe(AXUIElementCreateApplication(pid)) } }
}

func whenInFront(_ now: Trip, _ process: NSRunningApplication, until: Date, then next: @escaping (Bool) -> Void) {
    guard trip === now else { return }
    if process.isActive { next(true); return }
    if Date() > until { next(false); return }
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { whenInFront(now, process, until: until, then: next) }
}

// The card stays and says in words what to do. No window opens, and no other card waits for it.
func giveUp(_ now: Trip, _ words: String, way: String, asks: Bool = false) {
    guard trip === now else { return }
    now.end()
    trip = nil
    notes[now.card.key] = Note(way: asks ? "Let InkHop open it\u{2026}" : way, more: words,
                               asks: asks, about: now.card)
    refresh()
}

// The system reports delivery to the app, with no selected chat identifier.
var sentChats = [String: Card]()
func directReply(_ now: Trip, link: URL?, process: NSRunningApplication?, error: Error?, cold: Bool) {
    guard trip === now else { return }
    let failure = "Open it in OpenBot: " + place(now.card)
    guard error == nil, link != nil, let process = process, process.bundleIdentifier == openBotID else {
        giveUp(now, failure, way: "Open it in OpenBot")
        return
    }
    // Wait briefly for OpenBot to come forward, stopping before the overall trip deadline.
    // Being in front shortens the wait; staying on another Space still moves the card to sentChats.
    let waitUntil = min(now.until.addingTimeInterval(-1), Date().addingTimeInterval(cold ? 20 : 5))
    whenInFront(now, process, until: waitUntil) { _ in
        guard trip === now else { return }
        now.end()
        trip = nil
        depart(now.card, "Sent to OpenBot", front: !(now.card.opened || visited.contains(now.card.mark))) { card in
            guard let current = currentCard(card) else { outdated(card); showsSeen = true; return }
            sentChats[current.key] = current
            undoUntil = .distantPast
            notes[current.key] = nil
        }
    }
}

// A click that reached its place: the card says so for a moment, then leaves.
func depart(_ card: Card, _ way: String, front: Bool, finish: @escaping (Card) -> Void = leave) {
    let key = card.key
    clicks += 1
    let note = Note(way: way, about: card, click: clicks)
    notes[key] = note
    leaving = (key, front, note.click)
    refresh()
    // Longer than a double click, so that its second half never lands on the next card.
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
        if notes[key] == note { finish(card) }
        if leaving?.click == note.click { leaving = nil }
        refresh()
    }
}

// The end of a click's short note. The list may have been rewritten since the last refresh, so it is read again
// here. A card that now says something else, or is not up to date, stays and says so, also in the seen pile.
func leave(_ card: Card) {
    if currentCard(card) != nil {
        undoUntil = .distantPast
        if save(card.mark, in: consumedFile) {
            consumed.insert(card.mark)
            notes[card.key] = nil
        } else {
            unsaved[consumedFile.path]?.removeValue(forKey: card.mark)
            notes[card.key] = Note(way: "Could not save. Try again", about: card)
        }
    } else {
        outdated(card)
        if readList()?.cards.contains(where: { $0.key == card.key }) == true { showsSeen = true }
    }
}

// The card says something else than the one clicked, or it is not up to date. Nothing was, or is now, pressed.
func outdated(_ shown: Card) {
    var found = [Card]()
    if let list = readList(), list.fresh { found = list.cards.filter { $0.key == shown.key } }
    if found.count == 1 && !found[0].stale {
        notes[shown.key] = Note(way: "Card changed. Click again", about: found[0])
    } else {
        notes[shown.key] = Note(way: "Not up to date",
                                more: "This card is not up to date. Check OpenBot for: " + place(shown), about: shown)
    }
}

func arrive(_ now: Trip) {
    guard trip === now else { return }
    now.end()
    trip = nil
    let front = !(now.card.opened || visited.contains(now.card.mark))
    guard currentCard(now.card) != nil else {
        outdated(now.card)
        refresh()
        return
    }
    save(now.card.mark, in: openedFile)      // only a proven arrival counts as a visit
    visited.insert(now.card.mark)
    // `depart` reads the visit, so what the card was before the click is passed on.
    depart(now.card, "Opened \u{2713}", front: front)
}

func follow(_ clicked: Card) {
    if leaving?.key == clicked.key { return }              // this card is already leaving
    if let running = trip {
        if running.card.key == clicked.key { return }      // this card already says "Opening"
        running.end()                                      // the newest click wins
        notes[running.card.key] = nil
        trip = nil
    }
    guard let card = currentCard(clicked) else {
        outdated(clicked)
        refresh()
        return
    }
    let there = place(card)
    let cold = NSRunningApplication.runningApplications(withBundleIdentifier: openBotID).isEmpty
    let seconds: TimeInterval = cold ? 30 : 15
    let now = Trip(card, seconds: seconds, late: ("Slow. Try again", "That took too long. Open " + there + " in OpenBot."))
    trip = now
    notes[card.key] = Note(way: "Opening\u{2026}")
    refresh()
    guard trip === now else { return }      // the list just read can end this trip: then OpenBot stays where it is
    DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { giveUp(now, now.late.words, way: now.late.way) }
    guard let openBot = NSWorkspace.shared.urlForApplication(withBundleIdentifier: openBotID) else {
        giveUp(now, "OpenBot is not on this Mac. This card comes from: " + there, way: "OpenBot not found")
        return
    }
    // The link of a channel card leads to the chat of its lead agent, so a channel card never uses it.
    let link: URL? = card.channel.isEmpty ? safeURL(card.link) : nil
    let options = NSWorkspace.OpenConfiguration()
    options.activates = true
    let answered: (NSRunningApplication?, Error?) -> Void = { process, error in
        DispatchQueue.main.async {
            guard trip === now else { return }
            if card.channel.isEmpty {
                directReply(now, link: link, process: process, error: error, cold: cold)
                return
            }
            guard error == nil, let process = process else {
                giveUp(now, "Open it in OpenBot: " + there, way: "Open it in OpenBot")
                return
            }
            whenInFront(now, process, until: min(now.until, Date().addingTimeInterval(cold ? 20 : 5))) { front in
                guard front else {
                    giveUp(now, "Open it in OpenBot: " + there, way: "Open it in OpenBot")
                    return
                }
                guard AXIsProcessTrusted() else {
                    giveUp(now, "Open it in OpenBot: " + there, way: "", asks: true)
                    return
                }
                road.async {
                    let result = choose(now, process)
                    DispatchQueue.main.async {
                        switch result {
                        case .there: arrive(now)
                        case .channel:
                            giveUp(now, "Pick the thread \u{201C}" + card.thread + "\u{201D} in " + card.channel
                                        + ". The channel is already open.", way: "Pick the thread")
                        case .twice:
                            giveUp(now, "Two places have this name. Yours: " + there, way: "Pick it in OpenBot")
                        case .maybeTwice:
                            giveUp(now, "Another channel may have this name. Yours: " + there, way: "Pick it in OpenBot")
                        case .unsure:
                            giveUp(now, "Not sure it opened. Look for " + there, way: "Check OpenBot")
                        case .closed:
                            // With known folders, this case means that one of them is closed.
                            let folder = card.folders.map(plain).joined(separator: " / ")
                            let which = folder.isEmpty ? "A folder" : "The folder " + folder
                            giveUp(now, which + " may be closed. Open it in OpenBot, then click this card. " + there,
                                   way: "Check the folder")
                        case .nowhere:
                            giveUp(now, "Not found. Check the server in OpenBot, then look for " + there,
                                   way: "Not found")
                        case .server:
                            // Every computer calls its own server "Local", so that name is not repeated.
                            let server = plain(card.serverName)
                            let named = server.isEmpty || server == "Local" ? "the right server" : "the server " + server
                            giveUp(now, "Find " + there + " in OpenBot, on " + named + ".", way: "Check the server")
                        case .sameName:
                            giveUp(now, "Could not check which server this is, so the card stays. Look for " + there
                                       + ", then close it with the cross.", way: "Check the server")
                        case .changed:
                            guard trip === now else { return }
                            now.end()
                            trip = nil
                            outdated(now.card)
                            refresh()
                        case .left: giveUp(now, "Open it in OpenBot: " + there, way: "Open it in OpenBot")
                        }
                    }
                }
            }
        }
    }
    if let link = link {
        NSWorkspace.shared.open([link], withApplicationAt: openBot, configuration: options, completionHandler: answered)
    } else {
        NSWorkspace.shared.openApplication(at: openBot, configuration: options, completionHandler: answered)
    }
}

// Only after a click on that line. macOS then asks once, and its settings page holds the switch.
func askPermission(_ card: Card) {
    guard currentCard(card) != nil else {
        outdated(card)
        refresh()
        return
    }
    let options = ["AXTrustedCheckOptionPrompt": true] as CFDictionary
    _ = AXIsProcessTrustedWithOptions(options)
    notes[card.key] = Note(title: "Turn on access",
                           words: "System Settings > Privacy & Security > Accessibility > InkHop Cards. "
                               + "Then click here.",
                           way: "Open " + place(card), about: card)
    refresh()
}

var undoUntil = Date.distantPast       // until then "Show hidden questions" may stand alone, as an undo

func offerUndo() {
    undoUntil = Date().addingTimeInterval(10)
    // The refresh timer rests while a mouse button is down, so the end of the undo has a timer of its own.
    let end = Timer(timeInterval: 10.1, repeats: false) { _ in endUndo() }
    RunLoop.main.add(end, forMode: .common)
}

func putAway(_ card: Card) {
    if let running = trip, running.card.key == card.key {
        running.end()
        trip = nil
    }
    save(card.mark, in: dismissedFile)
    hidden.insert(card.mark)
    notes[card.key] = nil
}

// Takes "Show hidden questions" off a panel with no card, at the latest deadline, mouse button down or not.
func endUndo() {
    guard Date() >= undoUntil else { return }
    refresh()
}

func dismiss(_ card: Card) {
    if !card.completion && !card.stale { offerUndo() }
    putAway(card)
    refresh()
}

// "Clear" beside "Seen, still open": the cross for every card of that pile, shown or folded. It answers nothing,
// and "Show N hidden questions" brings them back.
func clearSeen() {
    let cards = look?.seen ?? []
    if cards.contains(where: { !$0.completion && !$0.stale }) { offerUndo() }
    for card in cards { putAway(card) }
    refresh()
}

// MARK: - The stack

var width: CGFloat = 248                             // wider above three cards, as the built-in cards are
let foldHeight: CGFloat = 34
let most: CGFloat = 236, least: CGFloat = 62      // the height of a card with its gap, at most and at least
let ink = NSColor(srgbRed: 0.157, green: 0.133, blue: 0.169, alpha: 1)
let orange = NSColor(srgbRed: 1, green: 0.66, blue: 0.42, alpha: 1)
let paper = NSColor(srgbRed: 1, green: 0.98, blue: 0.94, alpha: 1)

// Where you left the stack: its top right corner, and whether it is folded.
struct Position: Codable {
    var right, top: Double
    var folded: Bool
}
let ownFolder = cardsFile.deletingLastPathComponent()
let positionFile = ownFolder.appendingPathComponent("position.json")
var position = (try? Data(contentsOf: positionFile)).flatMap { try? JSONDecoder().decode(Position.self, from: $0) }
var folded = position?.folded == true      // only the line above the cards shows
var showsSeen = false                      // the questions that you have opened and not answered show too
var steady: (key: String, high: CGFloat)?  // the row just clicked does not shrink while a double click can end
var steadies = 0

// Keeps that row as tall as it is, so that the second half of a double click never lands on the row below.
func keepRow(_ key: String, _ high: CGFloat) {
    steady = (key, max(high, steady?.key == key ? steady!.high : 0))
    steadies += 1
    let mine = steadies
    DispatchQueue.main.asyncAfter(deadline: .now() + NSEvent.doubleClickInterval) {
        guard mine == steadies else { return }
        steady = nil
        if NSEvent.pressedMouseButtons == 0 { refresh() }      // else the next timed refresh
    }
}

func keepPosition() {
    position = Position(right: Double(panel.frame.maxX), top: Double(panel.frame.maxY), folded: folded)
    writePosition()
}

func writePosition() {
    guard let now = position, let data = try? JSONEncoder().encode(now),
          (try? data.write(to: positionFile, options: .atomic)) != nil else { return }
    try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: positionFile.path)
}

// The top right corner and the free part of its screen. A place on a screen that is gone does not count.
func spot() -> (area: NSRect, right: CGFloat, top: CGFloat)? {
    if let kept = position,
       let screen = NSScreen.screens.first(where: { $0.frame.contains(NSPoint(x: kept.right - 20, y: kept.top - 20)) }) {
        let area = screen.visibleFrame
        return (area, min(CGFloat(kept.right), area.maxX), min(CGFloat(kept.top), area.maxY))
    }
    let screen = (panel.isVisible ? panel.screen : nil) ?? NSScreen.main ?? NSScreen.screens.first
    guard let area = screen?.visibleFrame else { return nil }
    return (area, area.maxX - 12, area.maxY - 12)
}

// A drawing is a page of your own that fills its frame. Without scripts, and with this rule in its head, only a
// second http-equiv line could still load something, so a page that has one is not shown.
let artFolder = ownFolder.appendingPathComponent("art", isDirectory: true)
let statePackFolder = ownFolder.appendingPathComponent("mascots", isDirectory: true)
let drawings: WKWebViewConfiguration = {
    let setup = WKWebViewConfiguration()
    setup.defaultWebpagePreferences.allowsContentJavaScript = false
    setup.websiteDataStore = .nonPersistent()
    return setup
}()
func isGeneratedArt(_ name: String) -> Bool {
    name.range(of: "^g-[0-9a-f]{20}$", options: .regularExpression) != nil && !name.contains("\n")
}
func mascotPicture(_ name: String?) -> NSView? {
    let parts = (name ?? "").split(separator: "/").map(String.init)
    guard parts.count == 2, mascotSenders.contains(parts[0]), mascotActions.contains(parts[1]) else { return nil }
    let roots = [packFolder, statePackFolder].compactMap { $0 }
    for root in roots {
        let file = root.appendingPathComponent(parts[0]).appendingPathComponent(parts[1] + ".gif")
        if let image = NSImage(contentsOf: file) {
            let picture = NSImageView()
            picture.image = image
            picture.imageScaling = .scaleProportionallyUpOrDown
            picture.animates = !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
            return picture
        }
    }
    return nil
}
func drawing(_ name: String) -> NSView? {
    guard name.range(of: "^[a-z0-9][a-z0-9-]{0,39}$", options: .regularExpression) != nil, !name.contains("\n"),
          let data = try? Data(contentsOf: artFolder.appendingPathComponent(name + ".html")), data.count <= 1024 * 1024,
          let page = String(data: data, encoding: .utf8), page.components(separatedBy: "<head>").count == 2,
          page.range(of: "http-equiv", options: .caseInsensitive) == nil
    else { return nil }
    let rule = "<head><meta http-equiv=\"Content-Security-Policy\" "
        + "content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:\">"
    let web = WKWebView(frame: .zero, configuration: drawings)
    web.loadHTMLString(page.replacingOccurrences(of: "<head>", with: rule), baseURL: nil)
    return web
}
func sample(_ icon: String) -> NSView? {
    guard let folder = samplesFolder, icons.contains(icon),      // fixed names only
          let image = NSImage(contentsOf: folder.appendingPathComponent(icon).appendingPathComponent("out")
              .appendingPathComponent(icon + ".gif")) else { return nil }
    let picture = NSImageView()
    picture.image = image
    picture.imageScaling = .scaleProportionallyUpOrDown
    picture.animates = !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
    return picture
}

// The picture of a card that has no other: a speech bubble, or a tick for a completed job, drawn here.
final class Art: NSView {
    private let shape = CAShapeLayer()
    private let done: Bool

    init(_ card: Card) {
        done = card.completion
        super.init(frame: .zero)
        wantsLayer = true
        // The colour of the place, by a word in its name.
        let colours: [(String, Int)] = [("design", 0xffdae9), ("engine", 0xffe3c3), ("master", 0xfff0b8),
                                        ("ontology", 0xcef2e5), ("team", 0xd8e8ff), ("doctor", 0xe9dfff)]
        let name = place(card).lowercased()
        let rgb = colours.first(where: { name.contains($0.0) })?.1 ?? (card.thread.isEmpty ? 0xffd9a8 : 0xffdfd6)
        layer?.backgroundColor = NSColor(srgbRed: CGFloat(rgb >> 16) / 255, green: CGFloat(rgb >> 8 & 255) / 255,
                                         blue: CGFloat(rgb & 255) / 255, alpha: 1).cgColor
        layer?.masksToBounds = true
        shape.strokeColor = ink.cgColor
        shape.fillColor = paper.cgColor
        shape.lineWidth = 3
        shape.lineCap = .round
        shape.lineJoin = .round
        layer?.addSublayer(shape)
    }
    required init?(coder: NSCoder) { nil }

    override func setFrameSize(_ newSize: NSSize) {
        super.setFrameSize(newSize)
        let path = CGMutablePath()
        path.move(to: CGPoint(x: 26, y: 10))
        path.addLine(to: CGPoint(x: 50, y: 10))
        path.addQuadCurve(to: CGPoint(x: 60, y: 20), control: CGPoint(x: 60, y: 10))
        path.addLine(to: CGPoint(x: 60, y: 36))
        path.addQuadCurve(to: CGPoint(x: 50, y: 46), control: CGPoint(x: 60, y: 46))
        path.addLine(to: CGPoint(x: 10, y: 46))
        path.addQuadCurve(to: CGPoint(x: 0, y: 36), control: CGPoint(x: 0, y: 46))
        path.addLine(to: CGPoint(x: 0, y: 20))
        path.addQuadCurve(to: CGPoint(x: 10, y: 10), control: CGPoint(x: 0, y: 10))
        path.addLine(to: CGPoint(x: 14, y: 10))
        path.addLine(to: CGPoint(x: 10, y: 0))
        path.closeSubpath()
        if done {
            path.move(to: CGPoint(x: 19, y: 29))
            path.addLine(to: CGPoint(x: 27, y: 21))
            path.addLine(to: CGPoint(x: 42, y: 37))
        } else {
            for x in [17, 30, 43] { path.addEllipse(in: CGRect(x: x - 2, y: 26, width: 4, height: 4)) }
        }
        let scale = max(0, min(newSize.width / 90, newSize.height / 64))
        var fit = CGAffineTransform(translationX: newSize.width / 2 - 30 * scale, y: newSize.height / 2 - 23 * scale)
            .scaledBy(x: scale, y: scale)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        shape.frame = bounds
        shape.path = path.copy(using: &fit)
        CATransaction.commit()
    }

    // It moves slowly, and stands still when macOS asks for less motion.
    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        shape.removeAllAnimations()
        guard window != nil, !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion else { return }
        let move = CABasicAnimation(keyPath: "transform.translation.y")
        move.fromValue = -2
        move.toValue = 3
        move.duration = 2.4
        move.autoreverses = true
        move.repeatCount = .infinity
        move.isRemovedOnCompletion = false
        shape.add(move, forKey: "move")
    }
}

final class CloseButton: NSButton {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    // The second half of a double click does nothing: by then another card can lie under the pointer.
    override func mouseDown(with event: NSEvent) {
        if event.clickCount < 2 { super.mouseDown(with: event) }
    }
    override func draw(_ dirtyRect: NSRect) {
        let round = bounds.insetBy(dx: 1.25, dy: 1.25), cross = bounds.insetBy(dx: 9, dy: 9)
        let circle = NSBezierPath(ovalIn: round)
        paper.setFill()
        circle.fill()
        ink.setStroke()
        circle.lineWidth = 2.5
        circle.stroke()
        let lines = NSBezierPath()
        lines.move(to: NSPoint(x: cross.minX, y: cross.minY))
        lines.line(to: NSPoint(x: cross.maxX, y: cross.maxY))
        lines.move(to: NSPoint(x: cross.minX, y: cross.maxY))
        lines.line(to: NSPoint(x: cross.maxX, y: cross.minY))
        lines.lineWidth = 2.5
        lines.lineCapStyle = .round
        lines.stroke()
    }
}

// Words in one look, at a fixed line height.
func styled(_ words: String, _ size: CGFloat, _ weight: NSFont.Weight, _ colour: NSColor = ink) -> NSAttributedString {
    let paragraph = NSMutableParagraphStyle()
    paragraph.minimumLineHeight = 16
    paragraph.maximumLineHeight = 16
    paragraph.lineBreakMode = .byWordWrapping
    return NSAttributedString(string: words, attributes: [
        .font: NSFont.systemFont(ofSize: size, weight: weight), .foregroundColor: colour, .paragraphStyle: paragraph])
}
// How many lines they take at this width.
func lineCount(_ words: NSAttributedString, _ width: CGFloat) -> Int {
    let box = words.boundingRect(with: NSSize(width: max(1, width), height: 2000), options: [.usesLineFragmentOrigin])
    return max(1, Int((box.height / 16).rounded(.up)))
}

// A click acts. A drag moves the whole stack and opens nothing.
class Handle: NSView {
    var resting: CGFloat = 1             // paler while the list is not refreshed
    private(set) var clicks = 1          // 2 and up: a later half of a double click
    private var pressedAt = NSPoint.zero, startedAt = NSPoint.zero
    private var dragging = false

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .pointingHand) }
    override func mouseDown(with event: NSEvent) {
        pressedAt = NSEvent.mouseLocation
        startedAt = window?.frame.origin ?? .zero
        dragging = false
        alphaValue = 0.6
    }
    override func mouseDragged(with event: NSEvent) {
        let now = NSEvent.mouseLocation
        if !dragging {
            guard hypot(now.x - pressedAt.x, now.y - pressedAt.y) >= 6 else { return }
            dragging = true
            alphaValue = resting
        }
        window?.setFrameOrigin(NSPoint(x: startedAt.x + now.x - pressedAt.x, y: startedAt.y + now.y - pressedAt.y))
    }
    override func mouseUp(with event: NSEvent) {
        alphaValue = resting
        clicks = event.clickCount
        if dragging { keepPosition() } else { clicked(at: convert(event.locationInWindow, from: nil)) }
    }
    func clicked(at point: NSPoint) {}
}

final class CardView: Handle {
    var card: Card
    var note = Note()
    private var warns = false            // it says "Not refreshed": neither mouse nor keyboard opens or asks anything
    let picture: NSView
    let title = NSTextField(wrappingLabelWithString: "")   // plain text: nothing from the question is interpreted
    let kind = NSTextField(labelWithString: "")
    let words = NSTextField(wrappingLabelWithString: "")
    let way = NSTextField(labelWithString: "")
    let rule = NSView()                                    // the ink line between picture and words
    let close = CloseButton(title: "", target: nil, action: nil)

    init(_ card: Card) {
        self.card = card
        let artName = card.art ?? ""
        let customDrawing = !artName.isEmpty && !isGeneratedArt(artName) ? drawing(artName) : nil
        picture = customDrawing ?? mascotPicture(card.mascot) ?? drawing(artName) ?? sample(card.icon) ?? Art(card)
        super.init(frame: NSRect(x: 0, y: 0, width: width - 8, height: least - 8))
        wantsLayer = true
        layer?.backgroundColor = paper.cgColor
        layer?.cornerRadius = 24
        layer?.masksToBounds = true
        layer?.borderWidth = 3
        layer?.borderColor = ink.cgColor
        addSubview(picture)
        rule.wantsLayer = true
        rule.layer?.backgroundColor = ink.cgColor
        addSubview(rule)

        for field in [title, words] {
            field.isSelectable = false
            field.cell?.truncatesLastVisibleLine = true
            addSubview(field)
        }
        kind.lineBreakMode = .byTruncatingTail
        addSubview(kind)
        way.lineBreakMode = .byTruncatingTail
        addSubview(way)

        close.isBordered = false
        close.target = self
        close.action = #selector(closed)
        close.setAccessibilityLabel("Close this card without opening it")
        addSubview(close)
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
    }
    required init?(coder: NSCoder) { nil }

    // Words that say what to do are never cut: such a card is as tall as they need, with its picture above them.
    private var whole: Bool { !note.words.isEmpty || card.agentFacts != nil }
    func wanted(_ wide: CGFloat) -> CGFloat {
        guard whole else { return 0 }
        let heads = min(2, lineCount(title.attributedStringValue, wide - 24))
        let lines = lineCount(words.attributedStringValue, wide - 24)
        return max(150, 40 + 7 + CGFloat(heads + lines) * 16 + 16 + 9)
    }

    // A tall card has its picture above the words, a small one beside them.
    func lay(_ size: NSSize) {
        setFrameSize(size)
        let wide = size.width, high = size.height
        layer?.cornerRadius = high >= 150 ? 24 : 18
        let above = high >= 150
        let top: CGFloat = above ? 7 : high < 76 ? 2 : 5, foot: CGFloat = above ? 9 : high < 76 ? 2 : 5
        let side: CGFloat = high < 76 ? 56 : 74
        let left: CGFloat = above ? 12 : side + 11
        let room = wide - left - 12 - (high < 80 ? 26 : 0)
        let titleRoom = above || high < 80 ? room : room - 26

        // What fits, the most needed first. A small card keeps one line for its title.
        let action: CGFloat = way.stringValue.isEmpty ? 0 : 16
        var spare = (above ? high - 40 : high) - top - foot - 16 - action - 16
        // Measured at the narrowest width that the words can get.
        let need = min(lineCount(words.attributedStringValue, above ? room : titleRoom), above ? 2 : 3)
        var heads = 1, lines = 1, named = false
        if need > 1 && spare >= 16 { lines = 2; spare -= 16 }
        if action == 0 && spare >= 16 { named = true; spare -= 16 }
        if above && lineCount(title.attributedStringValue, room) > 1 && spare >= 16 { heads = 2; spare -= 16 }
        if need > lines && spare >= 16 { lines += 1 }
        if whole {                                     // the card is tall enough for all of them: see wanted()
            heads = min(2, lineCount(title.attributedStringValue, room))
            lines = lineCount(words.attributedStringValue, room)
            named = false
        }

        let head = CGFloat(heads) * 16, body = CGFloat(lines) * 16, sub: CGFloat = named ? 16 : 0
        let block = head + sub + body
        var ceiling = high, start = action > 0 ? high - top : ((high + block) / 2).rounded(.down)
        if above {
            ceiling = top + block + action + foot
            start = ceiling - top
            picture.frame = NSRect(x: 0, y: ceiling + 3, width: wide, height: high - ceiling - 3)
            rule.frame = NSRect(x: 0, y: ceiling, width: wide, height: 3)
        } else {
            picture.frame = NSRect(x: 0, y: 0, width: side, height: high)
            rule.frame = NSRect(x: side, y: 0, width: 3, height: high)
        }
        close.frame = NSRect(x: wide - 34, y: high - 34, width: 26, height: 26)
        // A text field keeps 2 points free on each side.
        title.maximumNumberOfLines = heads
        title.frame = NSRect(x: left - 2, y: start - head, width: titleRoom + 4, height: head)
        kind.isHidden = !named
        kind.frame = NSRect(x: left - 2, y: start - head - sub, width: room + 4, height: 16)
        words.maximumNumberOfLines = lines
        let below = start - head - sub
        let beside = !above && below > high - 30       // the first line would run under the cross
        words.frame = NSRect(x: left - 2, y: below - body, width: (beside ? titleRoom : room) + 4, height: body)
        way.isHidden = action == 0
        way.frame = NSRect(x: left - 2, y: foot, width: room + 4, height: 16)
    }

    func show(_ card: Card, _ note: Note, pale: Bool) {
        self.card = card
        self.note = note
        let name = (card.completion ? "\u{2713} Completed \u{00B7} " : "") + place(card)
        let opens = card.channel.isEmpty
            ? (card.link.contains("?thread=") ? "Open thread" : "Open chat")
            : "Open channel"                        // only the parent channel may be pressed
        let asked = card.agentName.map { "New agent: " + $0 }
        title.attributedStringValue = styled(note.title.isEmpty ? asked ?? name : note.title, 13, .heavy)
        kind.attributedStringValue = styled(opens, 13, .medium, ink.withAlphaComponent(0.65))
        words.attributedStringValue = styled(note.words.isEmpty ? card.agentFacts ?? card.question : note.words, 13, .regular)
        // A card that is not up to date opens nothing, so it offers no action.
        warns = pale && leaving?.key != card.key
        let action = warns ? "Not refreshed" : note.way
        way.attributedStringValue = styled(action, 13, .bold)
        resting = pale ? 0.75 : 1
        alphaValue = resting
        // Who asks stays in the words that are read out and shown on hover.
        let full = [card.title, title.stringValue, action.isEmpty ? opens : "", words.stringValue, action, note.more]
            .filter { !$0.isEmpty }.joined(separator: ". ")
        toolTip = full
        setAccessibilityLabel(full)
    }

    @objc func closed() { dismiss(card) }
    override func hitTest(_ point: NSPoint) -> NSView? {
        guard let hit = super.hitTest(point) else { return nil }
        return hit.isDescendant(of: close) ? hit : self
    }
    // The warning on screen counts, also when the list has recovered and the card is not drawn again yet.
    private func act(asking: Bool) -> Bool {
        guard !warns else { return false }
        keepRow(card.key, frame.height + 8)
        if asking { askPermission(card) } else { follow(card) }
        return true
    }
    // A double click on the card whose trip runs is no click elsewhere. Any other press leaves the time alone.
    override func mouseDown(with event: NSEvent) {
        if event.clickCount > 1, let running = trip, running.card.key == card.key { running.pressedAgain() }
        super.mouseDown(with: event)
    }
    override func clicked(at point: NSPoint) {
        guard clicks < 2 else { return }     // the cards may have moved under the pointer since the first click
        _ = act(asking: note.asks && way.frame.contains(point))
    }
    override func accessibilityPerformPress() -> Bool { act(asking: note.asks) }
}

// One line that folds something: the whole stack, or the questions that you have opened and not answered.
final class FoldView: Handle {
    var act: () -> Void = {}
    var words = "" {
        didSet {
            needsDisplay = true
            setAccessibilityLabel(words)
        }
    }
    override init(frame: NSRect) {
        super.init(frame: frame)
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
    }
    required init?(coder: NSCoder) { nil }

    override func draw(_ dirtyRect: NSRect) {
        let style: [NSAttributedString.Key: Any] = [.font: NSFont.boldSystemFont(ofSize: 13), .foregroundColor: ink]
        let size = (words as NSString).size(withAttributes: style)
        let pill = NSRect(x: bounds.maxX - size.width - 30, y: 5, width: size.width + 26, height: bounds.height - 8)
        ink.setFill()
        NSBezierPath(roundedRect: pill.offsetBy(dx: 0, dy: -3), xRadius: pill.height / 2, yRadius: pill.height / 2).fill()
        let shape = NSBezierPath(roundedRect: pill, xRadius: pill.height / 2, yRadius: pill.height / 2)
        orange.setFill()
        shape.fill()
        ink.setStroke()
        shape.lineWidth = 2.5
        shape.stroke()
        (words as NSString).draw(at: NSPoint(x: pill.minX + 13, y: pill.midY - size.height / 2), withAttributes: style)
    }
    override func clicked(at point: NSPoint) { if clicks < 2 { act() } }     // once for a double click
    override func accessibilityPerformPress() -> Bool {
        act()
        return true
    }
}

// The cards lie in here. Each has the hard shadow of the built-in cards below it.
final class Flipped: NSView {
    override var isFlipped: Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        ink.setFill()
        for card in subviews.compactMap({ $0 as? CardView }) {
            let round = card.layer?.cornerRadius ?? 24
            // Only outside the card, so that a pale card does not turn dark.
            NSGraphicsContext.saveGraphicsState()
            let outside = NSBezierPath(rect: bounds)
            outside.append(NSBezierPath(roundedRect: card.frame, xRadius: round, yRadius: round))
            outside.windingRule = .evenOdd
            outside.addClip()
            NSBezierPath(roundedRect: card.frame.offsetBy(dx: 0, dy: 5), xRadius: round, yRadius: round).fill()
            NSGraphicsContext.restoreGraphicsState()
        }
    }
}

let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: width, height: least),
                    styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
panel.isOpaque = false
panel.backgroundColor = .clear
panel.level = .floating
panel.hidesOnDeactivate = false
panel.allowsToolTipsWhenApplicationIsInactive = true      // a card holds its longer message in the hover text
panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
let scroll = NSScrollView(frame: panel.contentLayoutRect)
scroll.drawsBackground = false
scroll.hasVerticalScroller = true
scroll.scrollerStyle = .overlay
let stack = Flipped()
scroll.documentView = stack
let container = NSView(frame: panel.contentLayoutRect)
panel.contentView = container
container.addSubview(scroll)
let banner = NSTextField(wrappingLabelWithString: "")
banner.font = .boldSystemFont(ofSize: 12)
banner.textColor = ink
banner.alignment = .center
banner.isSelectable = false
let strip = NSView()                   // the cream box around those words
strip.wantsLayer = true
strip.layer?.backgroundColor = paper.cgColor
strip.layer?.cornerRadius = 12
strip.layer?.borderWidth = 2.5
strip.layer?.borderColor = ink.cgColor
strip.addSubview(banner)
container.addSubview(strip)
// The height that the words take, wrapped, in a box this wide.
func bannerHeight(_ wide: CGFloat) -> CGFloat {
    let box = NSRect(x: 0, y: 0, width: wide - 16, height: 2000)
    return ceil(banner.cell?.cellSize(forBounds: box).height ?? 18)
}
let head = FoldView(frame: .zero), fold = FoldView(frame: .zero)
head.act = {
    folded.toggle()
    refresh()
    keepPosition()
}
fold.act = {
    showsSeen.toggle()
    refresh()
}
let clear = FoldView(frame: .zero)
clear.words = "Clear"
clear.setAccessibilityLabel("Clear the seen questions")
clear.act = { clearSeen() }
container.addSubview(head)
stack.addSubview(fold)
stack.addSubview(clear)

// Everything that the stack shows. The same look needs no new drawing.
struct Look: Equatable {
    var front = [Card](), seen = [Card]()
    var lines = [String]()
    var hiddenWords = ""
    var notes = [String: Note]()
    var fresh = false, unfolded = false, folded = false
    var area = NSRect.zero
    var steady: CGFloat = 0
}
var look: Look?
var last: CardList?                    // the last list that could be read
var views = [String: CardView]()
var listed: Set<String>?                 // the keys of the list before, to tell a new question

// The watcher keeps the crosses, so it is asked to forget them. This opens, answers and approves nothing.
let restoreFile = dismissedFile.deletingLastPathComponent().appendingPathComponent("restore.json")
let back = FoldView(frame: .zero)
back.act = {
    if save("all", in: restoreFile) {
        undoUntil = .distantPast
        let done = Set((last?.cards ?? []).filter { $0.completion }.map { $0.mark })
        hidden.formIntersection(done)        // a closed completed card stays closed
        // A cross that still waits to be saved is undone too: written later, it would hide its card again.
        let kept = unsaved[dismissedFile.path]?.filter { $0.key.hasPrefix("complete:") } ?? [:]
        unsaved[dismissedFile.path] = kept.isEmpty ? nil : kept
        showsSeen = true
        folded = false
    }
    refresh()
}
container.addSubview(back)

// The panel goes when no card is left, so the same offer also sits in the menu bar while there is something to
// bring back.
final class Restorer: NSObject {
    @objc func restore(_ sender: Any?) { back.act() }
}
let restorer = Restorer()
var menuItem: NSStatusItem?
func offerInMenuBar(_ words: String) {
    if words.isEmpty {
        if let item = menuItem { NSStatusBar.system.removeStatusItem(item) }
        menuItem = nil
        return
    }
    let item = menuItem ?? NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    menuItem = item
    item.button?.title = "↶"
    item.button?.toolTip = words
    item.button?.setAccessibilityLabel(words)
    item.button?.target = restorer
    item.button?.action = #selector(Restorer.restore(_:))
}

func stackCards(_ cards: [Card]) -> [Card] {
    let available = cards.filter { !hidden.contains($0.mark) && !consumed.contains($0.mark) }
    var stillSent = [String: Card]()
    for card in available {
        if let sent = sentChats[card.key], sameRoute(sent, card) { stillSent[card.key] = card }
    }
    sentChats = stillSent
    return available.filter { sentChats[$0.key] == nil }
}

// Reveal the current sent cards without opening a link or restoring a cross.
func showSentChats() {
    sentChats.removeAll()
    showsSeen = true
    folded = false
    refresh()
}
final class SentChatAction: NSObject {
    @objc func show(_ sender: Any?) { showSentChats() }
}
let sentChatAction = SentChatAction()
var sentChatItem: NSStatusItem?
func offerSentChats(_ available: Bool) {
    if available && sentChatItem == nil {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.title = "↗"
        item.button?.toolTip = "Show sent chat cards to retry"
        item.button?.setAccessibilityLabel("Show sent chat cards to retry")
        item.button?.target = sentChatAction
        item.button?.action = #selector(SentChatAction.show(_:))
        sentChatItem = item
    } else if !available, let item = sentChatItem {
        NSStatusBar.system.removeStatusItem(item)
        sentChatItem = nil
    }
}

func refresh() {
    if let list = readList() { last = list }
    let fresh = last?.fresh == true
    var keys = Set<String>(), cards = [Card](), unclear = false
    for card in last?.cards ?? [] {
        if card.key.isEmpty || !keys.insert(card.key).inserted { unclear = true } else { cards.append(card) }
    }
    if last != nil {                   // forget what the watcher has taken off the list
        let marks = Set(cards.map { $0.mark })     // other words: the card shows again
        consumed.formIntersection(marks)
        hidden.formIntersection(marks)
        visited.formIntersection(marks)
        notes = notes.filter { key, note in
            guard let card = cards.first(where: { $0.key == key }) else { return false }
            return note.about.map { sameRoute($0, card) } ?? true
        }
        if let running = trip {
            let card = cards.first(where: { $0.key == running.card.key })
            if card == nil || !fresh || card!.stale || !sameRoute(card!, running.card) {
                running.end()      // nothing more is pressed for a card that changed, left or stopped updating
                trip = nil
                notes[running.card.key] = card.map {
                    Note(way: "Changed. Try again",
                         more: "This card changed or stopped updating. Check OpenBot for: " + place($0), about: $0)
                }
            }
        }
    }
    func been(_ card: Card) -> Bool { card.opened || visited.contains(card.mark) }
    let live = stackCards(cards)
    offerSentChats(!sentChats.isEmpty)
    let front = live.filter { card in
        if let now = leaving, now.key == card.key { return now.front }
        return !been(card)
    }
    let seen = live.filter { card in !card.completion && been(card) && !front.contains(card) }
    describeForCards(front + seen)

    // Bridges only the time until the watcher has seen a card being closed here.
    let justHidden = cards.filter { !$0.stale && !$0.completion && hidden.contains($0.mark) }.count
    var lines = last?.status.lines() ?? []
    let asked = FileManager.default.fileExists(atPath: restoreFile.path)
    let recovery = last?.status.showHidden(justHidden: justHidden, asked: asked) ?? ""
    let uncertain = last?.status.manualRecoveryPending == true || (!fresh && !recovery.isEmpty)
    offerInMenuBar(fresh && !recovery.isEmpty ? recovery : (uncertain ? "Restore manually hidden questions" : ""))
    // A manual hide briefly offers undo on the desktop.
    let offer = fresh && Date() < undoUntil
    let hiddenWords = offer ? last?.status.showHidden(justHidden: justHidden, asked: asked) ?? "" : ""
    if !fresh { lines.insert("Updates paused. Check OpenBot.", at: 0) }
    if unclear && !lines.contains(missingCards) { lines.append(missingCards) }
    if !unsaved.isEmpty { lines.append("Could not save. A closed card may come back later.") }

    if folded, let before = look, before.front.isEmpty, !front.isEmpty { folded = false }      // new cards show themselves
    if last != nil {                   // a new question does so also beside cards that are folded away
        if let before = listed, front.contains(where: { !$0.completion && !before.contains($0.key) }) { folded = false }
        listed = keys
    }
    if !folded, position?.folded == true {      // unfolded by itself: a restart of this window must not fold it again
        position?.folded = false
        writePosition()
    }
    guard let here = spot() else {
        panel.orderOut(nil)
        look = nil
        return
    }
    let next = Look(front: front, seen: seen, lines: lines, hiddenWords: hiddenWords, notes: notes, fresh: fresh, unfolded: showsSeen,
                    folded: folded, area: here.area, steady: steady?.high ?? 0)
    if next == look { return }
    look = next

    // Every card is as large as the screen allows. Then come more columns, and only a very long list scrolls.
    let total = front.count + seen.count
    width = total > 3 ? 288 : 248
    banner.stringValue = lines.joined(separator: "\n")
    var header: CGFloat = lines.isEmpty ? 0 : bannerHeight(width - 8) + 18      // the narrowest it gets
    let crown: CGFloat = total == 0 ? 0 : foldHeight, between: CGFloat = folded || seen.isEmpty ? 0 : foldHeight
    let button: CGFloat = hiddenWords.isEmpty ? 0 : foldHeight
    let room = max(least, here.area.height - 24 - header - button - crown - between)
    let shown = folded ? [] : front, again = folded || !showsSeen ? [] : seen
    var columns = 1
    func rows(_ count: Int) -> Int { (count + columns - 1) / columns }
    while rows(shown.count) + rows(again.count) > max(1, Int(room / least)),
          columns < max(1, Int(here.area.width / width)) { columns += 1 }
    func view(_ card: Card) -> CardView {
        if let known = views[card.key], known.card.art == card.art, known.card.mascot == card.mascot,
           known.card.icon == card.icon, place(known.card) == place(card), known.card.completion == card.completion { return known }
        views[card.key]?.removeFromSuperview()
        let new = CardView(card)
        views[card.key] = new
        stack.addSubview(new)
        return new
    }
    let lots = CGFloat(max(1, rows(shown.count) + rows(again.count)))
    let tall = floor(max(least, min(most, room * 0.72 / lots))), wide = CGFloat(columns) * width
    var y: CGFloat = 0, used = Set<String>()
    func put(_ cards: [Card]) {
        for start in stride(from: 0, to: cards.count, by: columns) {
            let row = cards[start..<min(start + columns, cards.count)].map { card -> CardView in
                let one = view(card)
                used.insert(card.key)
                one.show(card, notes[card.key] ?? Note(), pale: !fresh || card.stale)
                return one
            }
            var high = row.reduce(tall) { max($0, $1.wanted(width - 8) + 8) }
            if let kept = steady, row.contains(where: { $0.card.key == kept.key }) { high = max(high, kept.high) }
            for (n, one) in row.enumerated() {
                one.lay(NSSize(width: width - 8, height: high - 8))
                one.setFrameOrigin(NSPoint(x: wide - CGFloat(n + 1) * width + 8, y: y + 2))
            }
            y += high
        }
    }
    put(shown)
    fold.isHidden = between == 0
    clear.isHidden = between == 0
    if between > 0 {
        fold.words = "Seen, still open \u{00B7} " + String(seen.count) + (showsSeen ? " \u{25B4}" : " \u{25BE}")
        // Each takes only the width of its pill, side by side at the right edge.
        let font = [NSAttributedString.Key.font: NSFont.boldSystemFont(ofSize: 13)]
        let pill = { (words: String) in ceil((words as NSString).size(withAttributes: font).width) + 30 }
        let room = pill(fold.words), beside = pill(clear.words)
        fold.frame = NSRect(x: wide - room, y: y, width: room, height: foldHeight)
        clear.frame = NSRect(x: wide - room - beside, y: y, width: beside, height: foldHeight)
        y += foldHeight
    }
    put(again)
    for (key, old) in views where !used.contains(key) {
        old.removeFromSuperview()
        views[key] = nil
    }

    if !lines.isEmpty { header = bannerHeight(wide - 8) + 18 }
    stack.needsDisplay = true
    guard total > 0 || !lines.isEmpty || button > 0 else { panel.orderOut(nil); return }
    let body = min(y, room + between), height = header + button + crown + body
    panel.setFrame(NSRect(x: max(here.area.minX, here.right - wide), y: max(here.area.minY + 8, here.top - height),
                          width: wide, height: height), display: true)
    strip.isHidden = lines.isEmpty
    if !lines.isEmpty {
        strip.frame = NSRect(x: 4, y: height - header + 2, width: wide - 8, height: header - 4)
        banner.frame = NSRect(x: 8, y: 7, width: wide - 24, height: header - 18)
    }
    back.isHidden = button == 0
    back.words = hiddenWords
    back.frame = NSRect(x: 0, y: body + crown, width: wide, height: button)
    head.isHidden = total == 0
    head.words = String(total) + " waiting for you" + (fresh ? "" : " (not refreshed)")
        + (folded ? "  \u{25BE}" : "  \u{25B4}")
    head.frame = NSRect(x: 0, y: body, width: wide, height: crown)
    scroll.isHidden = body == 0
    scroll.frame = NSRect(x: 0, y: 0, width: wide, height: body)
    stack.frame = NSRect(x: 0, y: 0, width: wide, height: y)
    panel.orderFrontRegardless()
}

// app.run() can activate a bare program while it starts. Wait until launch finishes before showing the panel.
final class Starter: NSObject, NSApplicationDelegate {
    var ownerTimer: Timer?
    var refreshTimer: Timer?
    func applicationDidFinishLaunching(_ notification: Notification) {
        app.setActivationPolicy(.accessory)
        refresh()
        // Also while a button is down.
        let ot = Timer(timeInterval: 1, repeats: true) { _ in leaveWithoutOwner() }
        RunLoop.main.add(ot, forMode: .common)
        ownerTimer = ot
        // Not while a button is down, so that a click starts and ends on the same card.
        let rt = Timer(timeInterval: 2, repeats: true) { _ in
            if NSEvent.pressedMouseButtons == 0 { refresh() }
        }
        RunLoop.main.add(rt, forMode: .common)
        refreshTimer = rt
    }
}
let starter = Starter() // the app holds its delegate weakly
app.delegate = starter
app.run()
