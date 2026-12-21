# Six-minute interview walkthrough

1. Open localhost:8080 using three separate browser profiles. Register three accounts. Create a board as the first user. Use Share to copy the room link. The password stays out of the URL.
2. Show that a wrong password fails. Join both guests with the correct one. Show the online count. Move pointers and draw a rectangle, arrow and pen stroke. Other clients see committed strokes at release. Use Select to drag and resize.
3. In developer tools choose Network → WS → Messages. Compare auth.success instance labels. With two replicas, different labels prove that live events crossed server boundaries. Watch ack and board.event. Do not display tokens publicly.
4. Refresh one browser. Inspect the board object and revision counts below. Point out that Redis only carries notifications. PostgreSQL still knows the entire drawing.
5. Stop the replica named in an auth.success frame. Use backend-1 for one and backend-2 for two. Draw from a surviving client. Watch the disconnected window return to Live and catch up. Restart the stopped service.
6. Switch an editor to viewer. Remove them and verify the dashboard replaces their canvas. Lock the room and try a new account. Download the entire board or selected objects from the remaining session as PNG, JPEG or PDF.

```powershell
docker compose exec postgres psql -U postgres -c "select b.id,b.title,b.current_revision,count(o.id) as objects from boards b left join board_objects o on b.id=o.board_id group by b.id order by b.updated_at desc limit 5"
docker compose stop backend-1
docker compose start backend-1
```

A useful interview distinction is that delivery can repeat or fail. A unique operation ID makes a repeated request safe. A version protects the object against stale editing. A revision identifies the next change every client needs.
