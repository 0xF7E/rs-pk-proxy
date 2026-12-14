-- Make Proxies: drop a decklist (.txt) on this app to render its card PNGs.
-- The app runs scripts/deck.py from the folder that holds the app. The PNGs go to
-- proxies/decks/<list>/cards/, and the app opens that folder when it is done.
-- Build: osacompile -o "Make Proxies.app" "scripts/Make Proxies.applescript"

on run
	set picked to choose file with prompt "Choose a decklist (.txt) to render:" with multiple selections allowed
	makeProxies(picked)
end run

on open dropped
	makeProxies(dropped)
end open

on makeProxies(decklists)
	set repo to do shell script "dirname " & quoted form of (POSIX path of (path to me))
	repeat with decklist in decklists
		set listPath to POSIX path of decklist
		set listName to do shell script "basename " & quoted form of listPath & " | sed 's/\\.[^.]*$//'"
		set outDir to repo & "/proxies/decks/" & listName
		set logFile to outDir & "/deck.log"
		display notification "Rendering the cards. This takes a few minutes." with title "Make Proxies" subtitle listName
		try
			do shell script "mkdir -p " & quoted form of outDir & " && cd " & quoted form of repo & ¬
				" && export LANG=en_US.UTF-8 && /usr/bin/python3 scripts/deck.py " & quoted form of listPath & ¬
				" --out " & quoted form of outDir & " > " & quoted form of logFile & " 2>&1"
			set summary to do shell script "grep -E '^[0-9]+ of [0-9]+ printings|^Not rendered' " & quoted form of logFile & " || true"
			do shell script "open " & quoted form of (outDir & "/cards")
			display dialog listName & return & return & summary buttons {"OK"} default button "OK" with title "Make Proxies"
		on error
			set details to do shell script "tail -n 5 " & quoted form of logFile & " 2>/dev/null || true"
			display dialog listName & ": the render stopped." & return & return & details & return & return & "Full log: " & logFile buttons {"OK"} default button "OK" with title "Make Proxies" with icon stop
		end try
	end repeat
end makeProxies
