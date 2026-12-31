// test_local.py inserts the production declarations and runs this offline when approved.
import Foundation

// PRODUCTION DECLARATIONS

final class Trip {
    let card: Card
    let until = Date.distantFuture
    init(_ card: Card) { self.card = card }
    func end() {}
}
struct NSRunningApplication { let bundleIdentifier: String? }
let openBotID = "fixture"
let app = NSRunningApplication(bundleIdentifier: openBotID)
let url = URL(string: "openbot://chat/local/example")!
var trip: Trip?
var clicks = 0, notes = [String: Note]()
var leaving: (key: String, front: Bool, click: Int)?
var showsSeen = false, folded = true, undoUntil = Date.distantPast
var hidden = Set<String>(), consumed = Set<String>(), visited = Set<String>()
var sentChats = [String: Card](), unsaved = [String: [String: Double]]()
let openedFile = URL(fileURLWithPath: "/opened"), dismissedFile = URL(fileURLWithPath: "/dismissed")
let consumedFile = URL(fileURLWithPath: "/consumed")
var writes = [URL: [String]]()
var list = (cards: [Card](), fresh: true)
func readList() -> (cards: [Card], fresh: Bool)? { list }
func refresh() {}
func place(_ card: Card) -> String { card.recovery }
func outdated(_ card: Card) { notes[card.key] = Note(way: "Changed") }
@discardableResult func save(_ mark: String, in file: URL) -> Bool {
    writes[file, default: []].append(mark)
    return true
}
var inFront = true
func whenInFront(_ now: Trip, _ process: NSRunningApplication, until: Date, then next: (Bool) -> Void) {
    next(inFront) // Same OS observation when the renderer accepts or rejects the destination.
}
func settle() { RunLoop.main.run(until: Date().addingTimeInterval(1.0)) }
func card(_ key: String, _ revision: String, opened: Bool = false, channel: String = "") -> Card {
    Card(key: key, title: key, question: revision, link: channel.isEmpty ? url.absoluteString : "",
         channel: channel, thread: "", recovery: key, icon: "", serverName: "local", mark: key + revision,
         stale: false, completion: false, opened: opened, own: true, threadUnique: true, channelUnique: true,
         folders: [], pinned: false, art: nil, mascot: nil, agentName: nil, agentFacts: nil)
}
func click(_ card: Card) -> Trip {
    let current = Trip(card)
    trip = current
    return current
}
let chat = card("chat", "one", opened: true), manual = card("other", "one")
let channel = card("channel", "one", channel: "team")
list.cards = [chat, manual, channel]
putAway(manual)
directReply(click(chat), link: url, process: app, error: NSError(domain: "launch", code: 1), cold: false)
precondition(notes[chat.key]?.way == "Open it in OpenBot" && sentChats.isEmpty)
precondition(stackCards(list.cards) == [chat, channel])

directReply(click(chat), link: url, process: app, error: nil, cold: false)
arrive(click(channel)) // Independent exact selection confirmed while the chat's note is still visible.
settle()
precondition(stackCards(list.cards).isEmpty && sentChats[chat.key] == chat)
precondition(writes == [dismissedFile: [manual.mark], openedFile: [channel.mark], consumedFile: [channel.mark]])
showSentChats()
precondition(stackCards(list.cards) == [chat] && showsSeen && !folded)
precondition(hidden == Set([manual.mark]))

inFront = false
directReply(click(chat), link: url, process: app, error: nil, cold: false)
settle()
precondition(stackCards(list.cards).isEmpty && sentChats[chat.key] == chat)
precondition(writes == [dismissedFile: [manual.mark], openedFile: [channel.mark], consumedFile: [channel.mark]])
showSentChats()
precondition(stackCards(list.cards) == [chat] && showsSeen && !folded)
inFront = true

let obsolete = click(chat)
let newer = click(channel)
directReply(obsolete, link: url, process: app, error: nil, cold: false)
precondition(trip === newer && sentChats.isEmpty)
directReply(click(chat), link: url, process: app, error: nil, cold: false)
let revised = card("chat", "two")
list.cards = [revised, manual, channel]
settle()
precondition(sentChats.isEmpty && stackCards(list.cards) == [revised])
directReply(click(revised), link: url, process: app, error: nil, cold: false)
list.fresh = false
settle()
precondition(sentChats.isEmpty && stackCards(list.cards) == [revised])
precondition(writes == [dismissedFile: [manual.mark], openedFile: [channel.mark], consumedFile: [channel.mark]])
