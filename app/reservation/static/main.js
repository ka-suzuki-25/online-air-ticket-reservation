
document.addEventListener("DOMContentLoaded", function () {

    // Departure and return dates cannot be set before today.
    const today = localDateToday();

    document
        .querySelectorAll('input[name="dep_date"], input[name="return_date"]')
        .forEach(function (dateInput) {
            dateInput.min = today;
        });

});


function localDateToday() {
    const today = new Date();

    return [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");
}
