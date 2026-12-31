# The page, the card and your own dashboard

## You already have a page

After the setup, **AutoMatic** is in the sidebar of Home Assistant. There is nothing to build. Administrators see the map, the controls and the photos. Everyone else in the house sees the watchdog buttons and the photos.

Not in your sidebar? Reload the browser. On a phone, close the app and open it again.

## Put the card on a dashboard you already have

**Edit > Add card > AutoMatic.** Administrators get a button on it that opens the map and controls.

If you prefer to write it:

```yaml
type: custom:auto-matic-card
```

## Make a separate dashboard for it

1. **Settings > Dashboards > Add dashboard > New dashboard from scratch.** Give it a name and choose **Create**.
2. Open it, choose **Edit**, then the three dots > **Raw configuration editor**.
3. Replace what is there with this and save:

```yaml
views:
  - title: AutoMatic
    icon: mdi:robot-vacuum
    type: sections
    max_columns: 2
    sections:
      - type: grid
        cards:
          - type: custom:auto-matic-card
            grid_options: {columns: full}
      - type: grid
        cards:
          - type: heading
            heading: Newest photo
          - type: picture-entity
            entity: image.automatic_latest_photo
            show_name: false
            show_state: false
            grid_options: {columns: full}
          - type: heading
            heading: The last day
          - type: history-graph
            hours_to_show: 24
            entities: [sensor.automatic_status]
            grid_options: {columns: full}
```

An entity has another name in your home? Look under **Settings > Devices & services > AutoMatic**.

## Let your AI do it

New to Home Assistant? An AI assistant can fit AutoMatic into the dashboard you have, in your own style.

**With an MCP server** it can do that itself. MCP is how an assistant such as Claude gets to use another program. It needs a server that can change dashboards, such as the community project [ha-mcp](https://github.com/homeassistant-ai/ha-mcp); follow its page to connect it. The [MCP server in Home Assistant itself](https://www.home-assistant.io/integrations/mcp_server/) is made for controlling devices, and its page does not mention dashboards.

> **Before you connect one:** an assistant with administrator rights can change your whole Home Assistant, and what it reads goes to the company that runs it. Make a backup first (**Settings > System > Backups**), let it ask before every change, and take the access away when you are done.

**Without MCP** the same text works in any AI chat: paste your dashboard's raw configuration under it, and paste the answer back.

```text
Help me add AutoMatic to my Home Assistant dashboard. I am a beginner.

About AutoMatic: it is a custom integration (https://github.com/iamtr0n/auto-matic).
- Its card is "type: custom:auto-matic-card". It needs no options.
- Its full page with the map and controls is at /auto-matic. A button can open it with
  tap_action: {action: navigate, navigation_path: /auto-matic}
- Useful entities: sensor.automatic_status and image.automatic_latest_photo.
  Check their real names in my system first.

What I want:
1. Look at my dashboard first. Tell me in plain words what you see and where AutoMatic would fit.
2. Show me the change before you make it, and keep a copy of the old configuration so I can go back.
3. Match the style, colours and cards I already use. Do not remove or move my other cards.
4. It must read well on a phone.
5. Do not start the robot, change the alarm, or change any other setting.
```
