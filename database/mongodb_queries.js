// Paste into mongosh or the MongoDB Compass shell.   use staysphere
use("staysphere");

// CRUD
db.guest_preferences.findOne({ customer_id: 1 });
db.customer_reviews.find({ rating: { $gte: 4 } }, { title: 1, rating: 1, _id: 0 }).sort({ rating: -1 });
db.guest_requests.insertOne({ customer_id: 3, booking_id: null, type: "Other", priority: "Low",
  description: "Demo request", status: "Open", notes: [], created_at: new Date() });
db.guest_requests.updateOne({ description: "Demo request" },
  { $set: { status: "In Progress" }, $push: { notes: { by: "admin", text: "Looking into it", at: new Date() } } });
db.guest_requests.deleteMany({ description: "Demo request" });

// Update operators: $set, $addToSet, $pull, $inc
db.guest_preferences.updateOne({ customer_id: 1 }, { $addToSet: { tags: "Loyalty Gold" } });
db.guest_preferences.updateOne({ customer_id: 1 }, { $pull: { tags: "Loyalty Gold" } });
db.customer_reviews.updateOne({ booking_id: 1 }, { $inc: { helpful_votes: 1 } });

// Embedded document query (dot notation)
db.guest_preferences.find({ "food.diet": "Vegetarian", "room.smoking": false });

// Aggregation: $match $group $sort $project
db.customer_reviews.aggregate([
  { $match: { rating: { $gte: 3 } } },
  { $group: { _id: "$room_id", avg: { $avg: "$rating" }, n: { $sum: 1 } } },
  { $sort: { avg: -1 } },
  { $project: { _id: 0, room_id: "$_id", avg: { $round: ["$avg", 2] }, n: 1 } }
]);

// $lookup + $unwind : reviews joined with guest preferences (reference by customer_id)
db.customer_reviews.aggregate([
  { $lookup: { from: "guest_preferences", localField: "customer_id", foreignField: "customer_id", as: "pref" } },
  { $unwind: "$pref" },
  { $group: { _id: "$pref.food.diet", avgRating: { $avg: "$rating" }, reviews: { $sum: 1 } } },
  { $sort: { avgRating: -1 } }
]);

// $unwind on arrays : most common preference tags
db.guest_preferences.aggregate([{ $unwind: "$tags" }, { $group: { _id: "$tags", n: { $sum: 1 } } }, { $sort: { n: -1 } }]);

// Index inspection
db.customer_reviews.getIndexes();
db.customer_reviews.find({ room_id: 7, rating: { $gte: 4 } }).explain("executionStats");
