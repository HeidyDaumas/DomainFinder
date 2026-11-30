# wordmark-domains in ChatGPT

ChatGPT does not run commands on your computer. It calls **MCP** tools at a
**public HTTPS address**. The idea:

1. run the wordmark-domains MCP server in HTTP mode, on your machine;
2. expose it over HTTPS through a tunnel;
3. register that address in ChatGPT as a custom MCP server.

ChatGPT then sees five tools: `setup_status`, `filter_words`,
`start_domain_search`, `get_screening` and `check_word`. It generates the
theme's words itself. No tool checks trademarks.

## 1. The tunnel

Any HTTPS tunnel works. Example with Cloudflare, no account needed:

```bash
brew install cloudflared
cloudflared tunnel --url http://127.0.0.1:8765
# prints an address like https://<random-words>.trycloudflare.com
```

Keep this terminal open.

## 2. The server

In a second terminal, with a secret in the path and the tunnel host allowed:

```bash
TOKEN=$(openssl rand -hex 16)
wordmark-domains mcp --http --port 8765 --path-token "$TOKEN" \
  --allowed-host <random-words>.trycloudflare.com
echo "https://<random-words>.trycloudflare.com/$TOKEN/mcp"
```

The last line is the address to give ChatGPT.

## 3. In ChatGPT

OpenAI often moves and renames this feature ("Developer mode", "Connectors",
"Apps", then "Plugins" in 2026), and it is limited to some plans. Look in the
settings for the option to **add a custom MCP server**, and check its exact
location in OpenAI's documentation. Then:

- URL: the `/mcp` address from step 2;
- authentication: none (the secret in the path stands in for it);
- enable the server in the conversation.

Then ask, for example: "With wordmark-domains, find names on the theme of
the sea with the .com and .ai available."

If your ChatGPT plan supports skills, you can also import the
`skill/wordmark-domains` folder. Its section 7 tells the model how to use the
MCP tools.

## Safety

- Anyone who knows the full address can send requests from your machine to
  the registries and sale pages. Keep the secret to yourself.
- Stop the tunnel (Ctrl-C) when you are done. A `trycloudflare.com` address
  changes on every launch.
- The tool reads and writes nothing but its cache
  (`~/.cache/wordmark-domains`), its reports (`~/wordmark-domains-runs`) and
  its configuration folder (`~/.config/wordmark-domains`). API keys are set
  on this machine (`wordmark-domains setup key NAME`), never in ChatGPT;
  restart the server afterwards.

For permanent access without your computer running, the server has to be
hosted (small VM or container) behind HTTPS. That is not provided here.
