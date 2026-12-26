"""Hand-written notice families for the synthetic benchmark. None describes a real event.

A family is one situation: every notice about it, plus the truth, stated independently of the engine.
Times are days relative to NOW. In texts, {a+3} renders as "Thursday, December 31", {b+3} as "12/31",
{c+3} as "Dec 31". `truth` is one of:
  ("out", start, end)     out of service between those days (end None = still open)
  ("fixed", start, day)   out from start, restored on day
  ("unsure",)             the notices cannot settle it: old with no update, undated, or contradictory
  ("info",)               not a disruption
"""

F = [
    # --- plain current outages, varied wording ---
    ("kent-lift", "building:kent-hall", "elevator", [(-1, "Kent Hall elevator out of service. The elevator in Kent Hall is out of service. Technicians are on site.")], ("out", -1, None)),
    ("pupin-lift", "building:pupin-hall", "elevator", [(-2, "Heads up: the lift in Pupin is not working. We are waiting for a part and will write again when it arrives.")], ("out", -2, None)),
    ("mudd-lift", "building:mudd-hall", "elevator", [(0, "Mudd: passenger elevator down. The passenger elevator serving Mudd is currently inoperable. Expected completion: {a+2}.")], ("out", 0, 3)),
    ("avery-door", "building:avery-hall", "entrance", [(-3, "The automatic door at the main entrance of Avery Hall is broken. Staff can open it by hand if you call ahead.")], ("out", -3, None)),
    ("butler-ramp", "building:butler-library", "ramp", [(-4, "Ramp closure at Butler Library. The ramp at Butler Library is closed for resurfacing through {a+5}. Please use the staffed side entrance.")], ("out", -4, 6)),
    ("wallach-lift", "building:wallach-hall", "elevator", [(-1, "Residents of Wallach Hall: elevator service is suspended until {c+4} while the motor is replaced.")], ("out", -1, 4)),
    ("lewisohn-entry", "building:lewisohn-hall", "entrance", [(-2, "Entrance closed at Lewisohn Hall. Because of falling plaster, the front entrance is blocked off until further notice.")], ("out", -2, None)),
    ("havemeyer-lift", "building:havemeyer-hall", "elevator", [(-5, "Elevator outage, Havemeyer. The elevator has been offline since {b-5}. Repairs should finish by {b+6}.")], ("out", -5, 7)),
    ("uris-path", "building:uris-hall", "path", [(-2, "Walkway beside Uris Hall closed. The walkway beside Uris Hall is closed for utility work from {a-2} through {a+8}.")], ("out", -2, 9)),
    ("jj-lift", "building:john-jay-hall", "elevator", [(-1, "John Jay: both lifts unavailable. Neither lift at John Jay is available today. Dining deliveries are being rerouted.")], ("out", -1, None)),
    ("fayer-building", "building:fayerweather-hall", "building", [(-1, "Fayerweather Hall is closed. Fayerweather Hall is closed because of a burst pipe. Classes have been moved; check with your instructor.")], ("out", -1, None)),
    ("hartley-ramp", "building:hartley-hall", "ramp", [(-3, "Hartley Hall ramp blocked. A delivery container is blocking the ramp at Hartley Hall. Removal is planned for {a+3}.")], ("out", -3, None)),
    # --- scheduled for later ---
    ("wien-planned", "building:wien-hall", "elevator", [(-1, "Planned maintenance at Wien Hall. The Wien Hall elevator will be out of service from {a+6} through {a+8}.")], ("out", 6, 9)),
    ("philosophy-planned", "building:philosophy-hall", "entrance", [(-6, "The entrance to Philosophy Hall will be closed on {a+4} until {a+5} for floor refinishing.")], ("out", 4, 6)),
    ("schermerhorn-planned", "building:schermerhorn-hall", "elevator", [(-2, "Schermerhorn elevator inspection. Annual inspection takes the elevator out of service starting {c+9} through {c+10}.")], ("out", 9, 11)),
    ("nwc-planned", "building:northwest-corner-building", "elevator", [(-3, "NWC elevator modernization begins {a+12}. The elevator will be unavailable from {a+12} through {a+40}.")], ("out", 12, 41)),
    ("carman-planned", "building:carman-hall", "elevator", [(-1, "Carman Hall residents: elevator shutdown from {b+3} to {b+5} for cable replacement.")], ("out", 3, 6)),
    ("math-planned", "building:mathematics-hall", "path", [(-4, "Scaffold work next to the Mathematics building. The pathway will be closed from {a+7} until {a+9}.")], ("out", 7, 10)),
    # --- finished or restored ---
    ("lerner-fixed", "building:lerner-hall", "elevator", [(-9, "Lerner Hall elevator out of service. The Lerner Hall elevator is out of service."), (-6, "Lerner Hall elevator restored. The elevator in Lerner Hall is back in service.")], ("fixed", -9, -6)),
    ("furnald-fixed", "building:furnald-hall", "elevator", [(-5, "The elevator at Furnald is down for repairs."), (-1, "Furnald update: repairs are complete and the elevator has reopened.")], ("fixed", -5, -1)),
    ("chapel-fixed", "building:st-pauls-chapel", "ramp", [(-12, "The ramp at St. Paul's Chapel is closed due to ice damage."), (-8, "The ramp at St. Paul's Chapel has been repaired and is now open.")], ("fixed", -12, -8)),
    ("buell-past", "building:buell-hall", "entrance", [(-14, "Buell Hall entrance closed from {a-12} through {a-10} for painting.")], ("out", -12, -9)),
    ("casa-past", "building:casa-italiana", "elevator", [(-20, "Casa Italiana: elevator out of service from {c-18} through {c-15}.")], ("out", -18, -14)),
    ("earl-fixed", "building:earl-hall", "entrance", [(-7, "The side entrance of Earl Hall is closed while the lock is replaced."), (-3, "Earl Hall: the side entrance is open again; the issue has been resolved.")], ("fixed", -7, -3)),
    # --- revisions that change the answer ---
    ("fairchild-extended", "building:fairchild-hall", "elevator", [(-6, "Fairchild elevator out of service from {a-6} through {a-1}."), (-2, "Fairchild elevator work extended. The elevator remains out of service from {a-6} through {a+6}.")], ("out", -6, 7)),
    ("chandler-shortened", "building:chandler-hall", "elevator", [(-8, "Chandler elevator closed from {a-8} through {a+10}."), (-3, "Chandler elevator: work finished early and the elevator is back in operation.")], ("fixed", -8, -3)),
    ("greene-relapse", "building:jerome-greene-hall", "elevator", [(-10, "Jerome Greene Hall elevator is out of service."), (-7, "Jerome Greene Hall elevator restored to normal operation."), (-1, "Jerome Greene Hall elevator is out of service again after a second fault.")], ("out", -1, None)),
    ("faculty-delay", "building:faculty-house", "elevator", [(-5, "Faculty House elevator is out of service. It is expected to be back in service soon."), (-1, "Faculty House elevator is still not working. The repair has not been completed.")], ("out", -5, None)),
    ("heyman-moved", "building:heyman-center", "elevator", [(-9, "Heyman Center elevator closed from {a+1} through {a+2}."), (-2, "Rescheduled: the Heyman Center elevator will be closed from {a+1} through {a+14}.")], ("out", 1, 15)),
    ("cs-wrong-lift", "building:computer-science-building", "elevator", [(-4, "Computer Science building: freight elevator out of service."), (-1, "Computer Science building: passenger elevator is back in service.")], ("out", -4, None)),
    # --- cannot be settled ---
    ("lenfest-old", "building:lenfest-hall", "elevator", [(-75, "Lenfest Hall elevator out of service. We apologize for the inconvenience.")], ("unsure",)),
    ("socialwork-old", "building:school-of-social-work", "entrance", [(-120, "School of Social Work: the rear entrance is closed until further notice.")], ("unsure",)),
    ("pulitzer-undated", "building:pulitzer-hall", "ramp", [(None, "The ramp adjacent to Pulitzer Hall is closed for repairs.")], ("unsure",)),
    ("schapiro-conflict", "building:schapiro-center", "elevator", [(-1, "Schapiro CEPSR elevator out of service."), (None, "The elevator in Schapiro CEPSR has been restored.")], ("unsure",)),
    ("warren-old", "building:warren-hall", "elevator", [(-40, "Warren Hall elevator is unavailable pending an inspection.")], ("unsure",)),
    # --- the shared link: affects many buildings ---
    ("dodge-out", "building:dodge-hall", "elevator", [(-1, "Dodge elevator on College Walk out of service. The Dodge elevator is out of service while a part is replaced.")], ("out", -1, None)),
    ("dodge-planned", "building:dodge-hall", "elevator", [(-3, "Dodge elevator maintenance. The Dodge elevator on College Walk will be closed from {a+5} through {a+6}.")], ("out", 5, 7)),
    ("dodge-fixed", "building:dodge-hall", "elevator", [(-8, "The Dodge elevator is not working."), (-5, "The Dodge elevator has been returned to service.")], ("fixed", -8, -5)),
    # --- not disruptions, or no place given ---
    ("low-hours", "building:low-library", "building", [(-2, "Low Library visitor hours. The Visitors Center in Low Library welcomes guests on weekdays.")], ("info",)),
    ("hamilton-tour", "building:hamilton-hall", "elevator", [(-2, "Hamilton Hall tour. Tours of Hamilton Hall meet by the elevator on the ground floor.")], ("info",)),
    ("noplace-lift", None, "elevator", [(-1, "Elevator out of service. The elevator in our building is out of service until further notice.")], ("out", -1, None)),
    ("noplace-ramp", None, "ramp", [(-2, "Ramp closed for repairs. The usual ramp is closed this week. Thank you for your patience.")], ("out", -2, None)),
]  # fmt: skip
