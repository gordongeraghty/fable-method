# Example: steering a running program from an app screen

This is an example. It adds no rule. The rules are in [../SKILL.md](../SKILL.md).

An MCP App is a small screen that a tool shows inside a chat program (the "host").
This example shows how a button on that screen can send your decision to the orchestrator.

Sources, opened 25 December 2026:

- [Stable specification, 2026-01-26](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx)
- [Type file, spec.types.ts](https://github.com/modelcontextprotocol/ext-apps/blob/main/src/spec.types.ts)

The two differ in places. A [draft](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/draft/apps.mdx) also exists and may change.

## The situation

The program is "Harbour Cafe website move". It has three tracks: `menu-page`, `opening-hours` and `photo-gallery`.
The `menu-page` track is on the Blocked-on-Human ledger. It needs your decision: keep or drop the old PDF menu.

## 1. You pick an answer

In the app, you open the blocked item and choose "Drop the old PDF menu".

## 2. The app checks what the host accepts

When the app starts, it sends `ui/initialize`. The answer includes `hostCapabilities`.
The app looks for `hostCapabilities.message?.text`, which means "this host accepts text messages from apps".

```json
{ "hostCapabilities": { "message": { "text": {} } } }
```

If `message` or `text` is missing, the app treats this as "no support" (see step 5).

## 3. The app sends the message

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "ui/message",
  "params": {
    "role": "user",
    "content": [
      { "type": "text", "text": "Harbour Cafe website move, track menu-page: drop the old PDF menu." }
    ]
  }
}
```

`content` is a list here, as in the type file. The 2026-01-26 page shows one object instead.

## 4. The orchestrator acts on it

The orchestrator treats the message as new input, not as proof that anything changed.

It reads the ledger row and the current state of the track again. Then it revises the contract
(`FILES`, `ACCEPT`, `CONSTRAINTS`, `MODEL`, `VERIFY`) and dispatches the track again.

The usual rules still apply: the `SESSIONS:` line comes before any file changes, and
the `BACKSTOP:` line comes from the orchestrator re-running the real checks itself.

## 5. When the message does not get through

| What happens | What the app does |
|---|---|
| No support: `message.text` is missing | Sends nothing. Shows the text so you can copy and paste it into the chat. |
| The answer is an error, such as code `-32000`, "Message sending denied" | Says the message was not sent. Shows the same text to copy. |
| The answer is a result with `isError: true` | Says the message was not delivered. Shows the same text to copy. |

In all three cases the item still shows as blocked. The app does not retry in a loop.

A message that does get through is still only a request. The app shows "sent", not "unblocked", until the orchestrator updates the ledger.

## What the message is not

An app message does not satisfy the `AUTH:` line.

It arrives with the role `user`, but the app wrote the text. The host may ask for your consent first, but it does not have to. Even if it does, the words are still the app's.

So publishing the new menu page still needs your own words in the chat. Until then, the report keeps this line:

`PENDING: publish the new menu page - awaiting your authorization`

## Where each field comes from

| Field | Stable page (2026-01-26) | Type file |
|---|---|---|
| `hostCapabilities` in the `ui/initialize` answer | Yes | Yes |
| `hostCapabilities.message.text` | Not listed | Yes, optional |
| `method: "ui/message"`, `params.role: "user"` | Yes | Yes |
| `params.content` | One object | A list |
| Success | Empty result `{}` | `isError` not set to `true` |
| Refusal or failure | Error with `code` and `message` | Result with `isError: true` |
