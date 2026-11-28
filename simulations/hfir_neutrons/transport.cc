// Room-boundary to detector-position neutron transport. Lengths in the input model are cm.
#include "G4Event.hh"
#include "G4LogicalVolume.hh"
#include "G4NistManager.hh"
#include "G4Orb.hh"
#include "G4PVPlacement.hh"
#include "G4ParticleGun.hh"
#include "G4PhysListFactory.hh"
#include "G4RunManager.hh"
#include "G4Neutron.hh"
#include "G4StackManager.hh"
#include "G4EventManager.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4UserStackingAction.hh"
#include "G4UserSteppingAction.hh"
#include "G4VUserDetectorConstruction.hh"
#include "G4VUserPrimaryGeneratorAction.hh"
#include "Randomize.hh"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {
constexpr double pi_value = 3.141592653589793;
constexpr double tally_radius = 15.;  // cm, empty volume centred at the wafer position
constexpr double lead = 10., rubber = 0.5, water = 20., rubber_density = 1.3;
double volume(double r) { return 4. * pi_value / 3. * r*r*r; }

double shield_mass(double r) { // grams, r is the radius of the empty cavity
    double outer_lead = r + lead, outer_rubber = outer_lead + rubber;
    return 11.35 * (volume(outer_lead) - volume(r))
         + rubber_density * (volume(outer_rubber) - volume(outer_lead))
         + (volume(outer_rubber + water) - volume(outer_rubber));
}

double cavity_radius() {
    double lo = 0., hi = 100.;
    for (int i = 0; i < 60; ++i) {
        double mid = (lo + hi) / 2.;
        if (shield_mass(mid) < 10000. * 453.59237) lo = mid;
        else hi = mid;
    }
    return (lo + hi) / 2.;
}

class Geometry : public G4VUserDetectorConstruction {
public:
    explicit Geometry(bool empty) : bare(empty) {}
    const double cavity = cavity_radius(), radius = cavity + lead + rubber + water;
    bool bare;
    G4LogicalVolume* tally = nullptr;

    G4VPhysicalVolume* Construct() override {
        auto nist = G4NistManager::Instance();
        auto vacuum = nist->FindOrBuildMaterial("G4_Galactic");
        auto pb = nist->FindOrBuildMaterial("G4_Pb");
        auto h2o = nist->FindOrBuildMaterial("G4_WATER");
        // Natural elemental boron dispersed in idealized polyisoprene (C5H8).
        auto polymer = new G4Material("Polyisoprene", 0.92*g/cm3, 2);
        polymer->AddElement(nist->FindOrBuildElement("C"), 5);
        polymer->AddElement(nist->FindOrBuildElement("H"), 8);
        auto loaded = new G4Material("BoratedRubber", rubber_density*g/cm3, 2);
        loaded->AddElement(nist->FindOrBuildElement("B"), 0.30);
        loaded->AddMaterial(polymer, 0.70);
        G4LogicalVolume* mother = nullptr;
        auto ball = [&](const std::string& name, double r, G4Material* mat, int depth) {
            auto solid = new G4Orb(name, r*cm);
            auto child = new G4LogicalVolume(solid, mat, name);
            auto pv = new G4PVPlacement(nullptr, {}, child, name, mother, false, depth);
            mother = child;
            return pv;
        };
        auto world = ball("world", radius+1., vacuum, 0);
        {
            // Nested equal-material layers mark first inward passages for splitting.
            for (int i=0; i<4; ++i) ball("water"+std::to_string(i), radius-i*5., bare ? vacuum : h2o, i);
            for (int i=0; i<3; ++i)
                ball("rubber"+std::to_string(i), cavity+lead+rubber*(1.-i/3.), bare ? vacuum : loaded, 4+i);
            ball("lead", cavity+lead, bare ? vacuum : pb, 7);
        }
        ball("cavity", cavity, vacuum, 0);
        ball("tally", tally_radius, vacuum, 0);
        tally = mother;
        return world;
    }
};

class Source : public G4VUserPrimaryGeneratorAction {
public:
    Source(const Geometry& geometry, int band, const char* energies)
        : geom(geometry), group(band) {
        if (energies) {
            incident.open(energies);
            if (!incident) throw std::runtime_error("Cannot open ambient source energies");
        }
        gun.SetParticleDefinition(G4Neutron::Definition());
    }
    void GeneratePrimaries(G4Event* event) override {
        // Rotational symmetry permits fixing the surface point and ray azimuth.
        const double mu = std::sqrt(G4UniformRand());
        gun.SetParticlePosition({0.,0.,geom.radius*cm + 1.e-5*cm});
        gun.SetParticleMomentumDirection({std::sqrt(1.-mu*mu), 0., -mu});
        double energy;
        if (group == 3) {
            if (!(incident >> energy) || !(energy > 0.) || !std::isfinite(energy))
                throw std::runtime_error("Missing or invalid primary neutron energy in eV");
        } else if (group == 0) {
            // Flux-weighted Maxwellian p(E) proportional to E exp(-E/kT).
            do { energy = -0.0253 * std::log(G4UniformRand()*G4UniformRand()); }
            while (energy < 0.001 || energy >= 0.4);
        } else {
            const double lo = group==1 ? 0.4 : 1.e5, hi = group==1 ? 1.e5 : 1.e6;
            energy = lo * std::pow(hi/lo, G4UniformRand());
        }
        gun.SetParticleEnergy(energy*eV);
        gun.GeneratePrimaryVertex(event);
    }
private:
    const Geometry& geom;
    int group;
    std::ifstream incident;
    G4ParticleGun gun{1};
};

class NeutronsOnly : public G4UserStackingAction {
    G4ClassificationOfNewTrack ClassifyNewTrack(const G4Track* t) override {
        return t->GetDefinition() == G4Neutron::Definition() ? fUrgent : fKill;
    }
};

class Score : public G4UserSteppingAction {
public:
    Score(const Geometry& geometry, const std::string& splitting, std::ostream& out)
        : geom(geometry), deep_split(splitting=="deep"), analog(splitting=="analog"), hits(out) {}
    void UserSteppingAction(const G4Step* step) override {
        auto pre = step->GetPreStepPoint();
        auto post = step->GetPostStepPoint();
        auto track = step->GetTrack();
        if (track->GetDefinition() != G4Neutron::Definition()) return;
        const double weight = pre->GetWeight();
        if (pre->GetPhysicalVolume()->GetLogicalVolume() == geom.tally) {
            int id = G4RunManager::GetRunManager()->GetCurrentEvent()->GetEventID();
            hits << id << ',' << pre->GetKineticEnergy()/eV << ','
                 << weight * step->GetStepLength()/cm << '\n';
        }
        if (analog || post->GetStepStatus() != fGeomBoundary) return;
        // Each depth has a target weight. A first inward passage splits
        // the neutron, and return passages at the same weight do not split.
        auto next = post->GetPhysicalVolume();
        if (!next) return;
        const int depth = next->GetCopyNo();
        if (depth < 1) return;
        constexpr int deep_exponents[] = {0, 1, 2, 3, 6, 8, 10, 12};
        const double target = std::ldexp(1., -(deep_split ? deep_exponents[depth] : depth));
        const int copies = static_cast<int>(std::lround(weight / target));
        if (copies <= 1) return;
        const double new_weight = weight / copies;
        track->SetWeight(new_weight);
        post->SetWeight(new_weight);
        auto stack = G4EventManager::GetEventManager()->GetStackManager();
        for (int i = 1; i < copies; ++i) {
            auto particle = new G4DynamicParticle(*track->GetDynamicParticle());
            auto child = new G4Track(particle, track->GetGlobalTime(),
                                     post->GetPosition() + 1.e-7*cm*post->GetMomentumDirection());
            child->SetParentID(track->GetTrackID());
            child->SetWeight(new_weight);
            stack->PushOneTrack(child);
        }
    }
private:
    const Geometry& geom;
    const bool deep_split;
    const bool analog;
    std::ostream& hits;
};
}

int main(int argc, char** argv) {
    if (argc < 6 || argc > 8) {
        std::cerr << "Usage: hfir_neutrons shield|bare group(0,1,2) histories seed hits.csv [standard|deep]\n"
                  << "Ambient: hfir_neutrons shield|bare 3 histories seed hits.csv analog energies_eV.txt\n";
        return 1;
    }
    const std::string mode = argv[1];
    const int group = std::stoi(argv[2]), histories = std::stoi(argv[3]);
    const long seed = std::stol(argv[4]);
    if ((mode!="shield" && mode!="bare") || group<0 || group>3 || histories<2 || seed<1)
        throw std::invalid_argument("Invalid transport configuration");
    const std::string split = argc >= 7 ? argv[6]
        : (mode == "shield" && group < 2 ? "deep" : "standard");
    if (group == 3 ? (argc != 8 || split != "analog")
                   : (argc == 8 || (split != "standard" && split != "deep")))
        throw std::invalid_argument("Invalid splitting mode or source file for group");
    std::ofstream out(argv[5]);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    auto geom = new Geometry(mode=="bare");
    out << std::setprecision(12)
        << "# mode=" << mode << " group=" << group << " histories=" << histories
        << " seed=" << seed << " splitting=" << split << " source_radius_cm=" << geom->radius
        << " tally_radius_cm=" << tally_radius << "\n# event,energy_eV,weighted_length_cm\n";
    out.flush();
    G4Random::setTheSeed(seed);
    G4RunManager manager;
    manager.SetUserInitialization(geom);
    G4PhysListFactory factory;
    manager.SetUserInitialization(factory.GetReferencePhysList("Shielding_HPT"));
    manager.SetUserAction(new Source(*geom,group,group==3 ? argv[7] : nullptr));
    // Atmospheric neutron showers can produce more neutrons through charged secondaries.
    if (group != 3) manager.SetUserAction(new NeutronsOnly());
    manager.SetUserAction(new Score(*geom,split,out));
    manager.Initialize();
    manager.BeamOn(histories);
    out << "# complete\n";
}
