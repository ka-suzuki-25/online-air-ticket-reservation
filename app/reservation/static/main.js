
document.addEventListener("DOMContentLoaded", function () {

    // ==========================================
    // SET MINIMUM DEPARTURE DATE TO TODAY
    // ==========================================

    const dateInput = document.getElementById("travel-date");

    if (dateInput) {
        const today = new Date();

        const localDate = [
            today.getFullYear(),
            String(today.getMonth() + 1).padStart(2, "0"),
            String(today.getDate()).padStart(2, "0")
        ].join("-");

        dateInput.min = localDate;
    }


    // ==========================================
    // HOMEPAGE FLIGHT SEARCH FORM
    // ==========================================

    const searchForm = document.getElementById("flightSearchForm");

    if (searchForm) {

        const tripType = document.getElementById("trip-type");
        const returnField = document.getElementById("return-date-field");
        const returnDate = document.getElementById("return-date");
        const departureDate = document.getElementById("travel-date");

        // Show or hide the return-date field.
        function updateReturnDateVisibility() {

            const isRoundTrip = tripType.value === "round_trip";

            returnField.hidden = !isRoundTrip;
            returnDate.disabled = !isRoundTrip;
            returnDate.required = isRoundTrip;

            if (isRoundTrip) {
                returnDate.min = departureDate.value || localDateToday();
            }
        }

        tripType.addEventListener(
            "change",
            updateReturnDateVisibility
        );


        // Update the minimum return date when departure date changes.
        departureDate.addEventListener("change", function () {

            returnDate.min = departureDate.value || localDateToday();

            if (
                returnDate.value &&
                returnDate.value <= departureDate.value
            ) {
                returnDate.value = "";
            }

        });


        // Initialize the correct return-date visibility.
        updateReturnDateVisibility();


        // ==========================================
        // FLIGHT SEARCH VALIDATION AND SUBMISSION
        // ==========================================

        searchForm.addEventListener("submit", function (event) {

            event.preventDefault();

            const departure = document.getElementById("departure").value.trim();
            const arrival = document.getElementById("arrival").value.trim();

            const date = departureDate.value;
            const selectedTripType = tripType.value;
            const returnValue = returnDate.value;

            const message = document.getElementById("search-message");

            message.textContent = "";

            // Check required fields.
            if (!departure || !arrival || !date) {

                message.textContent =
                    "Please complete all flight search fields.";

                return;
            }


            // Departure and destination cannot be identical.
            if (departure.toLowerCase() === arrival.toLowerCase()) {

                message.textContent =
                    "Departure and destination must be different.";

                return;
            }


            // Departure date cannot be in the past.
            if (date < localDateToday()) {

                message.textContent =
                    "Please select today or a future date.";

                return;
            }


            // Validate round-trip dates.
            if (selectedTripType === "round_trip") {

                if (!returnValue) {

                    message.textContent =
                        "Please select a return date.";

                    return;
                }

                if (returnValue <= date) {

                    message.textContent =
                        "The return date must be after the departure date.";

                    return;
                }
            }


            // Build flight-search URL parameters.
            const searchParams = new URLSearchParams({

                departure: departure,
                arrival: arrival,
                travel_date: date,
                trip_type: selectedTripType

            });


            // Include return date for round trips.
            if (selectedTripType === "round_trip") {

                searchParams.set("return_date", returnValue);

            }


            // Redirect to Flask flight-search route.
            window.location.href =
                "/flights/search?" + searchParams.toString();

        });

    }


    // ==========================================
    // HOMEPAGE DESTINATION CARDS
    // ==========================================

    const destinationCards = document.querySelectorAll(
        ".destination-card[data-destination]"
    );

    destinationCards.forEach(function (card) {

        card.addEventListener("click", function () {

            const destination = card.dataset.destination;

            const arrivalInput = document.getElementById("arrival");

            if (arrivalInput) {

                // Automatically populate the destination field.
                arrivalInput.value = destination;

                // Scroll to the flight-search section.
                const searchSection = document.getElementById("flight-search");

                if (searchSection) {
                    searchSection.scrollIntoView({
                        behavior: "smooth",
                        block: "start"
                    });
                }

                // Focus the destination input.
                arrivalInput.focus();

            }

        });

    });

});


// ==========================================
// GET TODAY'S LOCAL DATE
// ==========================================

function localDateToday() {

    const today = new Date();

    return [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");

}
