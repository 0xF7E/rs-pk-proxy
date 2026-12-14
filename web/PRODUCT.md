# Proxy Studio

## Platform
Static web app for desktop and phone. HTML, TypeScript, Canvas and local browser storage.

## Workflow
Players search for an exact EX-era printing or import a text decklist, preview individual cards, and build one working deck. A new deck starts empty. Single PNG downloads are independent of deck membership. ZIPs contain one PNG per printing at 600 DPI for Proxxied. Only the working list persists across refreshes. The renderer must stay client-side.

## Assumptions
A compact working list lets a player check quantities while reviewing artwork. Imports always append, adding quantities for matching printings. Clear deck starts over. A player may be at a desk or on a phone in a well-lit play space.
